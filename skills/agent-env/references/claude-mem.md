# claude-mem 接入全流程

claude-mem 给 Agent 装上跨会话记忆：会话里的工具活动被观察器转写成"观察"，存进 SQLite 与向量库，
下次开会话时相关记忆自动注入上下文。

---

## 一、数据怎么流

```text
Agent 钩子 → claude-mem hook <agent> <event> → worker(HTTP) → 观察器(Claude Code SDK 子进程)
          → 模型 → 写 SQLite → 同步向量库 → 下个会话自动注入上下文
```

它有两副面孔：

| | 依附于 | 生效范围 |
| --- | --- | --- |
| **Claude Code 插件**（钩子、MCP、技能） | Claude Code CLI | 只在 Claude Code 里生效 |
| **独立 worker + 观察器**（常驻服务 + SDK 子进程） | node、bun，外加一个 Claude Code CLI | 对所有 Agent 生效 |

要跨 Agent，就要用第二副面孔：worker 常驻，各 Agent 的钩子把事件喂给它。

---

## 二、前置

| 需要 | 说明 |
| --- | --- |
| node + npm | `npx claude-mem` |
| bun | 跑 worker 与钩子启动器 |
| uv | 向量检索的 chroma 依赖 |
| Claude Code CLI | 观察器拿它当 SDK 运行时；**装之前先把它的数据目录搬到目标盘** |

**装之前**把 claude-mem 的数据目录 junction 到目标盘，否则安装器会先把数据库建在系统盘，
你再搬就多一份"两份数据"要收拾。

---

## 三、装完必跑的三件事

安装器和 setup 向导会用表单里的 provider 配置**重写 `.env`**，也会把 `settings.json` 重置成默认值。
所以每次 `install` / `repair` 之后都要重跑：

```bash
# ① 把插件钩子改回命令字符串形式（某些 Claude Code 版本不支持钩子的 args 字段，
#    命令被当无参调用：打印 usage 就退出，钩子等于没装）
python <skill>/scripts/claude-mem-hooks-fix.py

# ② 恢复观察器凭据
python <skill>/scripts/claude-mem-env-restore.py

# ③ 把 settings.json 里不能丢的键补回去（向量函数名、wrapper 路径、检索阈值）
python <skill>/scripts/claude-mem-settings-restore.py

npx claude-mem restart
```

**③ 为什么不能省**：向量函数名退回默认值时，向量库会用英文 ONNX 模型，中文检索基本失效，
而界面上只看得出"搜不准"。

---

## 四、观察器凭据

观察器要把工具活动转成记忆，得能调模型。两种情况。

### 走网关（第三方 API、自建中转）

Claude Code 自己用什么，观察器就用同一套。凭据写在 claude-mem 数据目录的 `.env`：

```text
ANTHROPIC_BASE_URL=<网关地址>
ANTHROPIC_AUTH_TOKEN=<token>
```

生效标志：日志里出现 `authMethod=Gateway`。

### 走 Claude Code 订阅登录

机器上有 `~/.claude/.credentials.json` 时，观察器直接用登录态，日志显示 `authMethod=Claude`。

### ⚠️ 网关 token 会轮换，`.env` 不会跟着变

**症状**：Claude Code 一切正常，观察器却一条不写，钩子弹

```text
Claude Code could not authenticate the observer
What to do: Run /login in Claude Code (or claude auth login in a terminal)
```

**这条提示是误导**——它是 claude-mem 对所有认证失败给出的通用文案，
走网关的人没有 Anthropic 账号，`/login` 跑了对任何事都没用。

真实错误在日志里，而且几乎总是同一个：

```text
[SDK] Starting SDK query {… authMethod=Gateway auth token (from ~/.claude-mem/.env)}
[SDK] ← Response received (54 chars) Failed to authenticate. API Error: 401 invalid api key
```

网关模式选对了、凭据文件也读到了，**只是里面的 token 是旧的**。
第三方网关轮换 key 之后，CLI 的 `settings.json` 里是新的、`.env` 里还是旧的，两边悄悄分叉。

**一分钟体检**（只打印 token 指纹，不打印明文）：

```powershell
pwsh -File <skill>/scripts/claude-mem-gateway-check.ps1
```

```text
[1] Claude Code settings.json
    TOKEN len=125 fp=66DF43E8510C
[2] claude-mem .env
    TOKEN len=125 fp=060713B4260B     ← 不一致 = 旧 token
[3] 比对
    不一致 ✗ —— .env 里是旧 token，观察器会拿到 401 invalid api key
```

**修法**：

```bash
python <skill>/scripts/claude-mem-env-restore.py   # 把 CLI 现行凭据抄回 .env
npx claude-mem restart
```

修完日志里应该出现：

```text
[SDK] ← Response received (… chars) <observation> <type>discovery</type> …
[DB]  STORED | obsIds=[12213]
```

---

## 五、逐个接入其余 Agent

各 Agent 的接入方式和产物：

| Agent | 接入方式 | 产物 |
| --- | --- | --- |
| Claude Code | 插件 + 钩子 | 插件配置目录下的 `settings.json`、插件缓存里的 `hooks.json` |
| Codex CLI | 原生钩子 | 数据目录下的 `hooks.json`、`config.toml`（客户端里要 `/hooks` 批准一次） |
| OpenCode | 插件 | 配置目录下的 `plugins/`、`opencode.json` |
| MiniMax Code | 钩子 + MCP | 数据目录下的 `hooks.json`、`mcp.json` |
| Cursor | 钩子 | 数据目录下的 `hooks.json` |
| Antigravity | 钩子 + MCP | 数据目录下的 `hooks.json` |
| Copilot in VS Code | 只有 MCP | 只有 MCP 配置——**这个客户端没有原生钩子，不捕获会话，只能检索** |
| DeepSeek Harness | 转录监听 | 数据目录下的 `transcript-watch.json` |

**向导里的"已连接"说的是检测结果**（这个工具有没有装），不等于真的接上了。
用脚本查真实产物：

```bash
python <skill>/scripts/claude-mem-agents.py
```

### 装之前先看版本

```bash
npx claude-mem --version
```

npm 上的最新版与本机插件版本可能差很多。**只想加一个钩子时不要顺手升级整套**——
新版会连插件文件、`.env`、`settings.json` 一起动。

---

## 六、中文向量模型（可选，但建议做）

内置的 `default` 是 chroma 的 ONNX 英文模型，下载地址写死在代码里换不了。
中文语料下它拉不开语义距离——搜"书签导出"排第一的可能是"运维手册"。

chroma 只暴露 6 个 embedding function：`default / cohere / openai / jina / voyageai / roboflow`，
后 5 个要各自的云 key。有任意 OpenAI 兼容的 embeddings 端点就能接管 `openai` 那个槽位。

**三个必须处理的坑**：

1. **单批上限**。多数国产端点一批最多 10 条，超了报错——子类里要对 `__call__` 分片。
2. **Chroma 按名字恢复 embedding function**。父类的 `build_from_config` 硬编码返回父类，
   子类会被悄悄换掉、分片也丢了。子类必须覆盖 `build_from_config`，并注册进 chroma 的注册表。
3. **换 embedding 必须重建 collection**（维度变了）。停 worker → 删向量库目录 → 启动 worker，
   源数据在 SQLite 里，worker 会自动回填。

### 效果对比

同一批中文 query，换向量模型前后：

| query | 换之前（英文 MiniLM） | 换之后（多语言模型） |
|---|---|---|
| 书签导出 | "冒烟测试新增非空数据库误报提示" ❌ | "设置页补充多浏览器书签导出步骤" ✓ |
| 管理员权限 | "全新数据库下 86 项…" ❌ | "App 移除全站鉴权状态并采用游客/管理员身份模型" ✓ |
| 今天天气 | 10 条乱结果 | 0 条 ✓（配合检索阈值） |

**顺带一个走不通的路**：库里通常还有一个中文友好的 FTS 表（`observations_fts`，
FTS5 加 `tokenize='trigram'`），但关掉向量库之后搜索走 `strategy:"sqlite"`，
实测**完全不过滤**——不同的词返回一模一样的结果。别指望这条路。

### 换模型时绕不开的坑

**坑一：包管理器缓存搬到目标盘后，环境要重建，下载源得换国内镜像。**
在包装器里写死镜像，不依赖调用方继承的环境。

**坑二：`--exclude-newer <日期>` 不能留。**
它是 claude-mem 用来钉依赖版本的；缓存搬空需要重新解析时，包管理器会去找"那一天的索引"，
镜像不提供 upload times → 解析失败。包装器里要把这个参数**连同它的值一起删掉**
（只删参数名、把日期值留下，会把日期当成包名去解析）。

**坑三：依赖版本要钉住。**
某些版本移除了下游包还在 import 的符号。要钉到兼容区间，例如 `pydantic<2.12`。

**坑四：旧 worker 会占着向量库的写入锁。**
worker 重启后如果老进程还活着，新 worker 会一直拒绝接管。处理：结束老进程 → 删锁文件 → 重启 worker。

**坑五：打包成 exe 后 `import.meta.url` 不是 exe 所在目录。**
它指向虚拟根，于是包装器找不到自己的配置文件、Python 也去虚拟根找入口文件。
要用 `process.execPath`。

**坑六：包装器转发 stdio 时，stdin 不能丢。**
接成空设备的话，SDK 写的消息根本到不了对方：轻则 MCP 连接 30 秒超时，
重则观察器**一条 observation 都产不出来**——而体检全绿、检索也能用（读的是旧数据），
唯一的现象就是**记忆数量不涨**。这个坑极其安静，不看日志根本发现不了。

修法：自己接上。

```js
const child = spawn(REAL, args, { stdio: ["pipe", "inherit", "inherit"], env });
process.stdin.pipe(child.stdin);
```

> 这六条症状都一样：语义检索**静默降级**成关键词检索，界面上只表现为"搜不准"。
> 排查时先看日志里有没有降级提示，能省很多时间。

---

## 七、检索阈值

向量库默认永远返回 top-K，哪怕一条都不匹配。所以界面上的条数恒等于页面上限，看着像"筛选没用"。

```json
{ "CLAUDE_MEM_SEARCH_MAX_DISTANCE": 0.6 }
```

写在 claude-mem 数据目录的 `settings.json`。改完必须重启 worker，这是 worker 级设置，API 参数覆盖不了。

经验值：≤0.6 时无关词返回 0 条，>0.8 又开始返回内容，<0.45 会丢召回。换向量模型后要重新标定。

---

## 八、常用命令

```bash
npx claude-mem doctor        # 健康检查
npx claude-mem status        # worker 状态、PID、端口
npx claude-mem start|stop|restart
npx claude-mem install --setup browser   # 网页向导
```

| 东西 | 位置 |
| --- | --- |
| 日志 | claude-mem 数据目录下的 `logs/claude-mem-YYYY-MM-DD.log`，本地时间 |
| 数据库 | 同目录 `claude-mem.db`，表有 observations、session_summaries、user_prompts |
| 向量库 | 同目录 `chroma/` |
| 网页 UI | `http://127.0.0.1:<端口>/` |

**端口不是固定的**：worker 启动时会挑一个没被占用的端口并记进 `settings.json` 的
`CLAUDE_MEM_WORKER_PORT`，重启后可能变。要 URL 就现查：

```powershell
npx claude-mem status | Select-String "Port"
```

连不上（浏览器报 `ERR_CONNECTION_REFUSED`）基本就是端口用错了。
