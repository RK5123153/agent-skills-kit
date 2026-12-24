# 排障速查

一条现象一行。先用体检脚本缩小范围，再回来查表。

```powershell
pwsh -File <skill>/scripts/env-health-check.ps1            # 布局与记忆库
pwsh -File <skill>/scripts/claude-mem-gateway-check.ps1     # 观察器凭据
```

---

## 一、记忆库

| 症状 | 原因 | 怎么修 |
| --- | --- | --- |
| 钩子报「无法认证观察器」，让你 `/login`，但 CLI 正常 | 网关 token 轮换，`.env` 里是旧的 | `claude-mem-gateway-check.ps1` 比对指纹 → `claude-mem-env-restore.py` → `npx claude-mem restart`。**别跑 `/login`**，那是给订阅登录的提示 |
| 日志 `API Error: 401 invalid api key` | 同上 | 同上 |
| 日志 `Not logged in · Please run /login` | `.env` 被安装器重写，凭据没了 | `claude-mem-env-restore.py`，确认日志有 `authMethod=Gateway` |
| 某个 Agent 的会话**从来没被捕获**（库里没有它的项目），但体检全绿 | 钩子配置里写死了已搬走的旧路径 → 命令每次都失败，**静默失效** | 搜钩子配置里的旧路径前缀，改成当前插件目录；改完手动跑一次钩子，确认有 JSON 输出 |
| 钩子完全不执行（打印 usage、进 REPL） | 客户端不支持钩子的 `args` 字段 | `claude-mem-hooks-fix.py` 把 args 内联进命令字符串 |
| 数据库里 0 条 | 钩子没生效 | 跑修复脚本，**开新会话**（插件钩子在会话启动时才读） |
| 记忆数量不涨，但体检全绿、检索也正常 | 包装器把子进程 stdin 接成空设备，SDK 消息传不到 CLI | 看日志里的 SDK 流提前结束；包装器 `stdio` 改成 `["pipe","inherit","inherit"]` 并接上 `process.stdin.pipe(child.stdin)` |
| 搜索换个词结果都一样、条数恒定 | 没有相关性阈值 | `CLAUDE_MEM_SEARCH_MAX_DISTANCE=0.6`，改完重启 worker |
| 中文搜不准、第一条总是错的 | 内置向量模型是英文的 | 换多语言向量模型，见 `references/claude-mem.md` 第六节 |
| 换向量模型后检索结果还是旧的 | collection 没重建，维度与函数还是旧的 | 停 worker → 删向量库目录 → 启动，等回填 |
| `ECONNREFUSED` | worker 继承的是已失效的代理端口或环境 | 重启 worker，从当前 shell 起 |
| `Claude executable not found`、observer provider paused | worker 只用 `where claude` 找 CLI，不扫包管理器全局目录 | 设 `CLAUDE_CODE_PATH` 绝对路径 |
| 语义检索**静默降级**成关键词检索 | 向量库起不来（依赖版本冲突、镜像超时、写锁被占） | 先看日志里的降级提示，再查 `references/claude-mem.md` 第六节那六个坑 |
| MCP 连接向量库 30 秒超时 | 包装器同样把 stdin 接成了空设备 | 同上，改包装器 stdio |
| 网页「请求」一直 Building | claude-mem 判定下一步要人来拍板 | 在那个会话里回答，它会收尾 |
| 装完一批 Agent 只有部分装上 | 某个 id 写错，整批 setup 以非零码中断 | 逐个 `--ide <id>` 重装 |

---

## 四类最常见的症状

| --- | --- | --- |
| 装完还是往系统盘写 | junction 晚于安装，或程序不认环境变量 | 先建链接再装；程序不认就走 junction |
| 观察器不写记忆，CLI 却正常 | 网关 token 轮换，`.env` 是旧的 | `claude-mem-gateway-check.ps1` → `env-restore` → `restart` |
| 某个 Agent 从没被捕获 | 它的钩子写死了已搬走的旧路径 | 改成当前插件目录；手动跑一次钩子验证 |
| 换个 Agent 就失忆 | 规矩和历史混在一个文件里 | 知识层进 claude-mem，规矩层留本地，桥用一行指针 |

完整表见上文；修法在对应章节里。

---

## 二、环境与布局

| 症状 | 原因 | 怎么修 |
| --- | --- | --- |
| 装完还是往系统盘写 | junction 晚于安装，或程序不认环境变量 | 先建链接再装；程序不认就走 junction |
| 数据分成了两份 | 先装后链接 | 合并两份，把老路径 link 到目标盘，删重复副本 |
| `Get-Item` 显示 LinkType 为空 | 应用自修复把链接换成了普通目录 | 定期复查；重建链接 |
| 目录改名失败（拒绝访问） | 有进程持有句柄 | 关掉占用它的程序，见 `references/install-agents.md` |
| 改了环境变量没反应 | 作用域是进程启动时 | 重开终端、重启 IDE、重启那个程序 |
| 改了 PATH 没反应 | 已在运行的父进程仍带旧 PATH | 重启父进程；常驻 worker 还要单独重启 |
| 某个客户端仍写系统盘 | 它有独立存储实现，不继承环境变量 | 在它自己的设置项里填目标目录 |
| 卸载/升级报「拒绝访问」 | 文件被占用 | 退出相关程序后重试 |
| `.ps1` 脚本中文乱码、语法报错 | Windows PowerShell 5.1 按 ANSI 读无 BOM 文件 | 写文件时带 UTF-8 BOM，或用 `pwsh` |
| 批处理里中文行丢首字节 | cmd.exe 的 UTF-8 指针错位 | `.cmd` 保持纯 ASCII，逻辑放 `.ps1` |
| 技能被误分类（安装行为变了） | 给自包含技能加了 `package.json` | 分发模型写进 manifest 的 `distribution` 字段 |

---

## 三、环境特有的坑：会变的代理端口

如果机器上有个本地代理，它每次重启都可能换端口。长驻的 worker 启动时继承的环境会一直用下去，
端口一失效：

- 观察器报 `ECONNREFUSED`，记忆不再产生
- 向量库报连接错误，语义检索静默降级成关键词检索，看着像"搜索没反应"

两种解法，可以都做：

| 做法 | 说明 |
| --- | --- |
| 重启 worker | 从当前 shell 起，环境是新的。代理端口每次变都要重做 |
| 自愈包装器 | 用包装器代替 CLI 与向量库启动器的路径，启动前探测代理端口，不通就摘掉代理变量直连 |

包装器核心逻辑：

```js
for (const key of ["http_proxy","https_proxy","HTTP_PROXY","HTTPS_PROXY","ALL_PROXY","all_proxy"]) {
  const v = process.env[key]; if (!v) continue;
  if (!(await alive(v))) delete process.env[key];
}
process.env.no_proxy = [process.env.no_proxy, "<api 域名>"].filter(Boolean).join(",");
```

---

## 四、排查顺序

1. **先跑体检脚本**。它会指出是布局问题还是凭据问题。
2. **再看日志**。claude-mem 的日志按天切分，本地时间；搜索 `authMethod`、`401`、降级提示。
3. **最后才手动试**。手工跑一次钩子命令，看有没有 JSON 输出——没有就是钩子路径或参数的问题。
