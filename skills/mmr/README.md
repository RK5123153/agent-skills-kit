# mmr — Agent 额度耗尽自动续跑

> MiniMax / Claude Code 额度窗口用完后，任务被硬生生打断？`mmr` 让它自己等窗口重置，然后**恢复同一个会话**接着干。

[English](#english) · [安装](#安装) · [用法](#用法) · [工作原理](#工作原理) · [配置](#配置) · [Windows / nvm 用户注意](#windows--nvm-用户注意)

---

## 为什么需要它

用 MiniMax 的 Anthropic 兼容端点跑 Claude Code 时，编程套餐有 **5 小时额度窗口**。窗口用完的那一刻，正在跑的任务会被直接打断——几百行代码改了一半，agent 也不知道自己做到哪儿。

大多数同类工具的做法是「看到 429 就等 5 小时」。**这是错的**：普通限流、网络抖动、服务过载都是 429/5xx，30 秒后重试就好。把它当额度耗尽处理，用户就白等 5 小时。

`mmr` 的核心就是把这两类分开：

| 失败类型 | 判定依据 | 处置 |
|---|---|---|
| **额度耗尽** | 错误文案命中额度特征（`insufficient balance` / `usage limit` / `额度不足`…） | 等到窗口重置，再恢复同一会话 |
| **疑似额度** | `无可用渠道` / `overloaded error` 等模糊特征 | 先短退避重试一次，连续两次才升级为长等待 |
| **瞬时故障** | 网络错误 / `too many requests` / 5xx | 短退避重试（5s → 15s → 45s → 120s） |
| **裸 429** | 只有状态码、没有额度特征 | 先当瞬时故障，连续 3 次再升级为长等待 |
| **无法识别** | 其它 | 重试一次，仍失败就停下并把原始输出交还给你 |

## 安装

```bash
# 从 npm（发布后）
npm install -g mmr

# 从源码
git clone <repo-url> && cd agent-skills-kit && npm install -g ./skills/mmr
```

要求 Node.js >= 18，无第三方依赖。

### 装完先跑一次 setup

```bash
mmr setup
```

它会做三件事：

1. **扫描 Claude Code 的安装位置**——每个人的装法都不一样（npm 全局 / 原生安装器 `~/.claude/local` / 桌面端内置 sidecar / nvm 切过版本留下的旧目录），所以不硬编码路径，而是按优先级扫一遍并列出候选：

   ```text
   扫描 Claude Code 安装位置
   ─────────────────────────────
     ● E:\nvm\v26.14.0\claude.CMD
         来源: PATH
     ● E:\.nodejs\claude.EXE
         来源: npm 全局目录 (E:\.nodejs)

   选中: E:\nvm\v26.14.0\claude.CMD（PATH）
   自检: ✔ 可用 2.1.337 (Claude Code)
   已写入配置: C:\Users\Administrator\.mmr\config.json
   已安装 skill: C:\Users\Administrator\.claude\skills\mmr\SKILL.md
   ```

2. **把选中的绝对路径写进配置**（`~/.mmr/config.json` 的 `agentBin`），之后不再靠 PATH 猜。
3. **安装 skill** 到 `~/.claude/skills/mmr/SKILL.md`——之后 Claude Code 遇到额度报错自己就知道该用 mmr，不用你手动提醒。

> 不想装 skill 就跳过这步，`mmr resume` 一样能用——skill 只是让 agent 更主动地调用它。

### 自动发现：不装也能用

即使不跑 `setup`，`mmr` 在运行时也会自己发现 Claude 的位置（`~/.claude/local` → PATH → npm 全局目录 → node 同目录 → 桌面端 sidecar）。`setup` 只是把结果固化下来，并顺手装 skill。


## 用法

```bash
# 第一次用：扫描 Claude 安装位置 → 写配置 → 装 skill
mmr setup

# 最常用：恢复当前目录最近的会话，额度耗尽时自动等待并续跑
mmr resume

# 指定会话
mmr resume --session 7865a2df-3c34-4874-9086-c2be39d9af1c

# 先看看会执行什么，不真跑
mmr resume --dry-run

# 只跑一次，不重试（排查问题用）
mmr resume --once

# 包裹任意命令，额度耗尽时等待后重跑同一条命令
mmr wrap -- npm run build

# 环境体检：依赖、配置、会话定位、上次成功时间
mmr doctor

# 最近一次失败被怎么判定的？要不要补条识别规则？
mmr learn
```

`mmr resume` 会自动完成这些事：

1. 找到当前工作目录下最近更新的那个会话（Claude Code 的 transcript 目录按 cwd 编码分目录）
2. 用 headless 模式（`claude -p --resume <id>`）恢复它，输出实时透传
3. 如果 agent 因为额度耗尽退出 → 算出窗口重置时刻 → 等待 → **用同一个会话再跑一次**
4. 期间随时 `Ctrl+C` 可中断

续跑时喂给 agent 的默认提示词是：

> 继续之前中断的任务。第一步先输出：当前进度、已完成与未完成清单、最后一个失败点。确认断点后再动手，不要重做已完成的部分。

—— 先让它自述进度再动手，避免上下文有缺口时盲跑烧额度。

## 工作原理

### 重置时间怎么算

优先级从高到低：

1. **额度探测器**（`quotaProbe`）—— 如果你配了可信的额度查询接口，以它为准
2. **错误体里的重置时刻** —— provider 直接告诉你的 `reset_at` / `retry-after`，最准
3. **滚动窗口推算** —— `最近一次成功的时刻 + 窗口长度`
4. **兜底** —— `现在 + 窗口长度`

第 3 条为什么用「最近一次成功」而不是「首次使用」：滚动窗口的额度从窗口内**最早**的请求开始释放，而我们只知道最近一次成功的时刻。用它 + 整窗长度等的是最保守的一刻——宁可多等十几分钟，也不要窗口还没松就醒来再撞一次墙。

### 状态与配置

- 配置：`~/.mmr/config.json`（`MMR_CONFIG` 可改路径）
- 状态：`~/.mmr/state.json`（`MMR_STATE` 可改路径），记最近成功时刻、最近失败输出、累计轮次

## 配置

```bash
mmr config show                      # 查看全部
mmr config set windowMinutes 300     # 额度窗口长度（分钟）
mmr config set bufferMinutes 5       # 窗口松了之后额外等的缓冲
mmr config set maxWaitMinutes 360    # 单次等待上限，超过就报错让人决定
mmr config set prompt "你的提示词"     # 续跑时喂给 agent 的话
```

| 配置项 | 默认 | 说明 |
|---|---|---|
| `agent` | `claude` | `claude`（Claude Code）/ `mcode`（MiniMax Code） |
| `agentBin` | 空 | agent 可执行文件路径 |
| `agentArgs` | 空 | 自定义参数模板，支持 `{sessionId}` `{prompt}` 占位 |
| `windowMinutes` | `300` | 额度窗口长度 |
| `bufferMinutes` | `5` | 窗口重置后的额外缓冲 |
| `maxWaitMinutes` | `360` | 单次等待上限 |
| `minWaitSeconds` | `30` | 算出的时刻已过去时的最短等待 |
| `maxRetries` | `20` | 最大重试轮数 |
| `transientBackoffSeconds` | `[5,15,45,120,300]` | 瞬时故障退避序列 |
| `bare429EscalateAfter` | `3` | 连续几次裸 429 后升级为额度耗尽 |
| `prompt` | 见上 | 续跑提示词 |
| `extraQuotaPatterns` | `[]` | 额外的额度识别正则（字符串数组） |
| `quotaProbe` | `null` | 额度查询器，见下 |

### 额度探测器（quotaProbe）

官方额度查询接口是否公开存在，我没能核实到文档，所以**默认留空**，用本地滚动窗口推算。如果你找到了可信的接口，填进来就能用：

```json
{
  "quotaProbe": {
    "type": "http",
    "url": "https://…",
    "headers": { "Authorization": "Bearer …" }
  }
}
```

或走命令：

```json
{ "quotaProbe": { "type": "command", "cmd": "my-quota-cli --json" } }
```

返回的 JSON 里认这些字段之一：`resetAt` / `reset_at` / `resetAtMs` / `remainingMs`。

### 自定义 agent 启动参数

```json
{
  "agentBin": "my-agent",
  "agentArgs": ["--resume", "{sessionId}", "{prompt}"]
}
```

注意语义：`agentBin` 是可执行文件，`agentArgs` 是**传给它的参数**，不含可执行文件本身。

> **Windows 路径注意**：配置是 JSON，反斜杠是转义符。写 `E:\nvm\nodejs\node.exe`
> 会被解析成 `E:` + 换行 + `vm...`，导致路径失效。两种正确写法：
> 用正斜杠 `E:/nvm/nodejs/node.exe`，或把反斜杠写成两个 `E:\\nvm\\nodejs\\node.exe`。

## Windows / nvm 用户注意

这几个坑我都踩过并写进代码里了，但你也该知道原因：

1. **`.cmd` shim 不会自动执行**。Windows 的 `CreateProcess` 只找「名字 + .exe」，不做 PATHEXT 解析，
   直接 `spawn('claude')` 会 ENOENT；npm 11 改用 `.exe` launcher 后又不一样。`mmr` 自己解析 PATHEXT，
   并对 `.cmd`/`.bat` 走 `cmd.exe /d /s /c ""路径" 参数"` 的双层引号形式。
2. **nvm 切 node 版本会让全局 CLI 凭空消失**。nvm-windows 会把旧 shim 重命名成
   `claude.exe.nvm-retired-<hash>`，同时把 npm 全局前缀指向新版本目录——
   于是「明明装过，命令却不见了」。`mmr doctor` 会直接告诉你这件事并给出修复命令。
3. **`mmr` 不会只依赖 PATH**。除了 PATH，还会搜 node 自己的目录、`~/.npm-global/bin`、
   `~/.local/bin`、`~/AppData/Roaming/npm` 等常见全局 bin 位置；实在找不到就用
   `agentBin` 配绝对路径。
4. **npm 11 默认不跑 postinstall**。装 `@anthropic-ai/claude-code` 时会警告
   `install-scripts not yet covered by allowScripts`；需要的话执行
   `npm install -g --allow-scripts=@anthropic-ai/claude-code`。
5. **JSON 里的 Windows 路径**要转义反斜杠（见上文配置章节）。



诚实列出来，免得你踩坑：

1. **额度窗口语义基于公开资料**。MiniMax 编程套餐普遍说法是 5 小时滚动窗口（新购套餐还叠加每周限额），但请以你控制台显示的「下次重置时间」为准。工具默认按 300 分钟滚动窗口算，配 `windowMinutes` 即可改。
2. **额度识别基于文案特征**。不同套餐、不同网关的报错文案不一样，认不出来时用 `mmr learn` 看判定结果，再用 `extraQuotaPatterns` 补规则。
3. **`mcode` 适配器的参数名未核实**。`--continue` / `--resume <id>` 来自社区资料，不是官方文档。用 `mcode` 的话建议先用 `agentArgs` 自己指定参数。
4. **不提供「查询剩余额度」的硬编码接口**。与其写死一个可能不存在的端点，不如留 `quotaProbe` 让你自己接。
5. **「恢复同一个会话」依赖 CLI 的续跑能力**。`claude -p --resume <id>` 已实测可用；其它 CLI 需要各自适配。

## 开发

```bash
npm test        # 32 个用例，含端到端 mock 验证
```

测试用假 agent 模拟「先报额度耗尽退出、后成功」，验证完整链路——不消耗真实额度，也不会真的等 5 小时。

## English

**mmr** resumes an interrupted agent task after the provider's usage quota window resets.

The hard part isn't waiting — it's telling *quota exhaustion* apart from *ordinary rate limiting*. Both surface as 429/5xx, but the first needs a multi-hour wait and the second needs 30 seconds. Most tools get this wrong and leave you waiting hours for a transient blip.

- Detects quota exhaustion from error text (English + Chinese), JSON error bodies, and `retry-after` / `reset_at` hints
- Falls back to a rolling-window estimate: `last successful request + window length` (deliberately conservative)
- Resumes **the same session** via `claude -p --resume <id>`
- Streams agent output live, `Ctrl+C` aborts a pending wait
- Pluggable quota probe if a trustworthy usage API exists
- Zero dependencies, Node >= 18, cross-platform

```bash
npm install -g mmr
mmr doctor     # environment check
mmr resume     # resume the latest session in this directory
mmr learn      # inspect how the last failure was classified
```

## License

MIT
