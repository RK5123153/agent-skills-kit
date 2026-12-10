# mmr — Agent 额度耗尽自动续跑

> MiniMax / Claude Code 额度窗口用完后，任务被硬生生打断？`mmr` 查清额度到底什么时候回来，等到那一刻**恢复同一个会话**接着干。

[English](#english) · [安装](#安装) · [用法](#用法) · [工作原理](#工作原理) · [配置](#配置) · [Windows / nvm 用户注意](#windows--nvm-用户注意)

---

## 为什么需要它

用 MiniMax 的 Anthropic 兼容端点跑 Claude Code 时，编程套餐有 **5 小时额度窗口**。窗口用完的那一刻，正在跑的任务会被直接打断——几百行代码改了一半，agent 也不知道自己做到哪儿。

大多数同类工具的做法是「看到 429 就等 5 小时」。**这是错的**：普通限流、网络抖动、服务过载都是 429/5xx，30 秒后重试就好。把它当额度耗尽处理，用户就白等 5 小时。

MiniMax 官方文档说得很直白：*「额度上限」和「请求速率上限是两回事。没到额度上限也可能被限流。」* 光看错误文案分不清这两者，但 **M Plan 有官方额度接口**，一查便知：

```text
GET {API 主机}/v1/token_plan/remains
Authorization: Bearer <M Plan API Key>
```

`mmr` 直接用它。于是：

| 失败类型 | 判定依据 | 处置 |
|---|---|---|
| **额度真的用尽** | 官方接口 `current_interval_remaining_percent` 掉到 0 | 等到接口给出的 `end_time`（**精确到秒**），再恢复同一会话 |
| **其实是限速** | 官方接口说额度还剩 97% | 短退避重试（5s → 15s → 45s → 120s），几十秒就过 |
| **周额度用尽** | 官方接口 `current_weekly_remaining_percent` 掉到 0 | 明说「等 5 小时救不了」，给出周窗口时刻和可选出路 |
| **疑似额度** | `无可用渠道` / `overloaded error` 等模糊特征 | 先短退避重试一次，连续两次才升级为长等待 |
| **瞬时故障** | 网络错误 / `too many requests` / 5xx | 短退避重试 |
| **裸 429** | 只有状态码、没有额度特征 | 先当瞬时故障，连续 3 次再升级为长等待 |
| **无法识别** | 其它 | 重试一次，仍失败就停下并把原始输出交还给你 |

## 安装

```bash
# 从 npm（发布后）
npm install -g mmr

# 从源码（复制一份到全局）
git clone <repo-url> && cd agent-skills-kit && npm install -g ./skills/mmr

# 本地开发（链接仓库，改代码即时生效）
cd agent-skills-kit/skills/mmr && npm link
```

要求 Node.js >= 18，无第三方依赖。

> **Windows / nvm 注意**：npm 的全局前缀就是当前 node 的安装目录（`E:\nvm\v26.14.0` 之类），
> `npm link` 会把 `<前缀>\node_modules\mmr` 软链到源码目录，并在 `<前缀>` 下生成 `mmr.cmd`。
> 想直接敲 `mmr`，得把这个前缀目录放进 PATH——否则命令「装好了却找不到」。
> `mmr doctor` 会把当前实际用的路径打出来。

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

# 查当前额度：5 小时窗口什么时候重置、还剩多少百分比
mmr quota
mmr quota --json          # 机器可读

# 环境体检：依赖、配置、会话定位、实时额度
mmr doctor

# 最近一次失败被怎么判定的？要不要补条识别规则？
mmr learn
```

`mmr resume` 会自动完成这些事：

1. **定位会话**——先找当前工作目录，再找它的上级目录，都没有才考虑全局（全局要 `--allow-global` 明确同意，因为它可能属于别的项目）。会话 id 从 transcript 里读真实值，不靠文件名猜。
2. 用 headless 模式（`claude -p --resume <id>`）恢复它，输出实时透传
3. 如果 agent 因为额度耗尽退出 → **调官方额度接口拿到确切的恢复时刻** → 等待 → **用同一个会话再跑一次**
4. 等待期间定期回查额度：提前放出来就立刻继续，不必死等到原定时刻
5. 期间随时 `Ctrl+C` 可中断；重跑 `mmr resume` 会接上同一个会话（会话 id 记在状态文件里）

续跑时喂给 agent 的默认提示词是：

> 继续之前中断的任务。第一步先输出：当前进度、已完成与未完成清单、最后一个失败点。确认断点后再动手，不要重做已完成的部分。

—— 先让它自述进度再动手，避免上下文有缺口时盲跑烧额度。

## 工作原理

### 重置时间怎么算

优先级从高到低：

1. **MiniMax 官方额度接口**（`/v1/token_plan/remains`）—— 返回的 `end_time` 就是窗口结束时刻，精确到秒，不加任何缓冲
2. **你自配的额度探测器**（`quotaProbe`）—— 配了就以它为准
3. **错误体里的重置时刻** —— provider 直接告诉你的 `reset_at` / `retry-after`
4. **滚动窗口推算** —— `最近一次成功的时刻 + 窗口长度`（官方接口不可用时的兜底）
5. **兜底** —— `现在 + 窗口长度`

第 4 条为什么用「最近一次成功」而不是「首次使用」：滚动窗口的额度从窗口内**最早**的请求开始释放，而我们只知道最近一次成功的时刻。用它 + 整窗长度等的是最保守的一刻——宁可多等十几分钟，也不要窗口还没松就醒来再撞一次墙。有了官方接口就不需要这条了。

### 额度接口怎么找到密钥

按顺序找，找到即止：

1. 环境变量 `MINIMAX_API_KEY`
2. 环境变量 `ANTHROPIC_AUTH_TOKEN`
3. 环境变量 `ANTHROPIC_API_KEY`
4. Claude Code 的 `settings.json` 里的 `env.ANTHROPIC_AUTH_TOKEN` / `env.ANTHROPIC_API_KEY`

API 主机同理，从 `ANTHROPIC_BASE_URL` 推（`https://api.minimaxi.com/anthropic` → `https://api.minimaxi.com/v1/token_plan/remains`），推不出来就试国内 `api.minimaxi.com` 和国际 `api.minimax.io` 两个官方主机。

**密钥不会写进 mmr 的配置文件**，也永远只以掩码形式打印。`~/.mmr/config.json` 里没有 `apiKey` 这一项就是这个原因。

### 状态与配置

- 配置：`~/.mmr/config.json`（`MMR_CONFIG` 可改路径）
- 状态：`~/.mmr/state.json`（`MMR_STATE` 可改路径），记最近成功时刻、会话 id、最近失败输出、累计轮次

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
| `windowMinutes` | `300` | 额度窗口长度（官方接口不可用时的兜底估算） |
| `bufferMinutes` | `5` | 窗口重置后的额外缓冲（官方接口给的是确切时刻，不加缓冲） |
| `maxWaitMinutes` | `360` | 单次等待上限 |
| `minWaitSeconds` | `30` | 算出的时刻已过去时的最短等待 |
| `maxRetries` | `20` | 最大重试轮数 |
| `transientBackoffSeconds` | `[5,15,45,120,300]` | 瞬时故障退避序列 |
| `bare429EscalateAfter` | `3` | 连续几次裸 429 后升级为额度耗尽 |
| `quotaPollSeconds` | `120` | 等待期间每隔多久回查一次额度 |
| `prompt` | 见上 | 续跑提示词 |
| `extraQuotaPatterns` | `[]` | 额外的额度识别正则（字符串数组） |
| `quotaProbe` | `null` | 自定义额度查询器，见下 |
| `minimax.baseUrl` | `null` | 覆盖 API 主机（一般不用填，从 `ANTHROPIC_BASE_URL` 就能推出来） |

### 自定义额度探测器（quotaProbe）

MiniMax 官方接口是默认路径，不用配置。如果你自己有更可信的额度接口（别的服务商、自建网关），可以显式配 `quotaProbe` 覆盖它：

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

1. **额度接口只对 M Plan 订阅密钥有效**。按量付费的普通 API Key 调 `/v1/token_plan/remains` 会返回 `2057 not token plan token`。这时额度探测失效，工具自动退回本地滚动窗口估算。
2. **额度接口按「套餐」聚合，不按模型细分**。官方只返回一个 `general` 桶。官方文档说明：Go / Explore / Build 套餐里 **M4、图像、视频模型只吃周额度**，其它模型两个窗口都吃——所以「5 小时窗口还有余额但仍然报 429」在换模型时是可能发生的，工具据此判定为速率限制并短退避。
3. **额度识别仍基于文案特征**。不同套餐、不同网关的报错文案不一样，认不出来时用 `mmr learn` 看判定结果，再用 `extraQuotaPatterns` 补规则。
4. **「报错说没额度、接口说额度还在」时会先信接口**。如果撞的其实不是套餐额度（比如账户余额不足），前两次会按限速短退避；从第三次起不再信接口，改按本地窗口估算等待。
5. **`mcode` 适配器的参数名未核实**。`--continue` / `--resume <id>` 来自社区资料，不是官方文档。用 `mcode` 的话建议先用 `agentArgs` 自己指定参数。
6. **「恢复同一个会话」依赖 CLI 的续跑能力**。`claude -p --resume <id>` 已实测可用；其它 CLI 需要各自适配。
7. **会话定位以 transcript 的时间戳为准**，不是文件 mtime（mtime 会被复制、备份、同步工具改写）。

## 开发

```bash
npm test        # 69 个用例，含端到端 mock 验证
```

测试用假 agent 模拟「先报额度耗尽退出、后成功」，再用一个本地假额度接口模拟官方接口的两种返回（额度用尽 / 额度充足），验证「按官方给的时刻等待」和「识别成限速不傻等」两条链路。**测试全程不碰真实 API、不消耗真实额度、也不会真的等 5 小时**——环境里的 MiniMax 密钥在测试中被清空。

## English

**mmr** resumes an interrupted agent task after the provider's usage quota window resets.

The hard part isn't waiting — it's telling *quota exhaustion* apart from *ordinary rate limiting*. Both surface as 429/5xx, but the first needs a multi-hour wait and the second needs 30 seconds. Most tools get this wrong and leave you waiting hours for a transient blip.

MiniMax ships an official M Plan quota endpoint (`GET /v1/token_plan/remains`), so `mmr` doesn't guess:

- **Asks the provider when the window actually resets** — `end_time` from the official API is exact to the second, no estimation
- **Tells exhaustion from throttling** — if the API still reports quota remaining, the 429 is rate limiting and gets a 30-second retry instead of a multi-hour wait
- **Detects quota exhaustion from error text** (English + Chinese), JSON error bodies, and `retry-after` / `reset_at` hints
- **Falls back to a rolling-window estimate** (`last successful request + window length`) when the API isn't reachable
- **Re-checks the quota while waiting** and continues early the moment it frees up
- **Resumes the same session** via `claude -p --resume <id>` — the id is read from the transcript itself, and a cross-project fallback has to be confirmed explicitly
- Streams agent output live, `Ctrl+C` aborts a pending wait
- Zero dependencies, Node >= 18, cross-platform

```bash
npm install -g mmr
mmr doctor     # environment check (incl. live quota snapshot)
mmr quota      # how much is left, and when the window resets
mmr resume     # resume the latest session in this directory
mmr learn      # inspect how the last failure was classified
```

## License

MIT
