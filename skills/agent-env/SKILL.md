---
name: agent-env
description: 在 Windows 上把多个 Agent 装到自定义目标盘、让它们共享同一个 claude-mem 记忆库，并把机器人与生图资产库按机器人隔离开——包括数据布局（junction 与环境变量）、在目标盘创建机器人（一个机器人一个工作区）、claude-mem 的接入与凭据维护、中文语义检索、跨 Agent 的记忆分工、以及生图资产库的读写隔离。当用户要批量装 Agent、要把程序和数据搬离系统盘、要新建机器人并让它直接落在目标盘、要排查 claude-mem 不写记忆或搜不准、要给多个 Agent 统一记忆、或要让每个机器人有各自的生图资产库时使用；不覆盖单个 Agent 的功能开发与文档写作。
---

# 多 Agent 环境与统一记忆

两件事：**把 Agent 装到目标盘**，以及**让它们共享一份记忆**。后者不是"所有 Agent 用同一个 MEMORY.md"，
而是分两层——共享的知识层归 claude-mem，各自的身份与规矩层留在自己的记忆文件里。

## 适用场景

用户说这些话时启用：「把这些 Agent 都装到 D 盘 / E 盘，C 盘别越涨越大」「装完还是往 C 盘写」「claude-mem 为什么不记了」「搜不准」「想让所有 Agent 共用一份记忆」「换个 Agent 就失忆」「新建机器人怎么直接落在目标盘」「每个机器人能不能有各自的生图资产库」。

不启用：单个 Agent 的功能开发；项目文档体系（`project-docs`）；学习笔记（`md-note-writer`）；既有代码库里的改动（`project-iteration`）。

## 核心结论（先看这个）

| 组成 | 内容 |
| --- | --- |
| 四层保障 | 安装位置 / 环境变量 / junction / 工具自身的「配置目录」，四层必须指向同一个地方 |
| 先建 junction 再装 | 顺序反了就会留下两份数据，搬一次漏一次 |
| claude-mem 接入 | 装 → 修钩子形式 → 恢复凭据 → 逐个 Agent 接入 → 中文向量 → 阈值 |
| 记忆两层 | **知识层**（跨 Agent 共享）归 claude-mem；**规矩层**（身份、硬约束）留在各自 MEMORY.md |
| 两个体检脚本 | `env-health-check.ps1` 查布局与记忆库；`claude-mem-gateway-check.ps1` 查观察器凭据 |
| 机器人与资产库 | **一个机器人一个工作区**；资产库读、写各走各的，面板归人 |

一句话记住最关键的那条：**观察器不写记忆，八成是网关 token 轮换了，不是缺账号。**

## 三条铁律

1. **不往系统盘装。** 程序和数据都落目标盘；系统盘只留必须的少量配置。
2. **junction 先于安装。** 先把老路径变成指向目标盘的链接，再让安装器往里写。
3. **规矩不靠语义检索。** 硬约束写进 Agent 自己的记忆文件；claude-mem 只存可检索的知识。

## 流程总览

```text
Phase 0  定目标盘与目录标准（选盘与空间、标准目录）
Phase 1  先建 junction 与环境变量（用户级环境变量、先改名备份再建链接、关占用程序【人工】）
Phase 2  装工具链与 Agent（包管理器→语言→CLI、桌面应用装时选路径）
Phase 3  接 claude-mem（修钩子形式、恢复凭据、逐个 Agent 接入、中文向量与阈值）
Phase 4  划清记忆分工（知识层→claude-mem、规矩层→本地、一行指针做桥）
Phase 5  机器人与资产库（一个机器人一个工作区、资产库按机器人隔离）
[Checkpoint 验收]   ← 体检脚本全绿才算完
```

## Phase 0 —— 定目标盘与目录标准

先问清楚三件事，缺一不可：

1. **哪块盘**（记作 `$TARGET`）。不要用系统盘。
2. **空间够不够**。Agent CLI 加依赖缓存，几十 GB 起；桌面应用另算。
3. **系统盘上还留着什么**。搬之前先量：哪些是数据（该搬）、哪些是程序（该重装到目标盘）。

标准布局（一种可行解，不是唯一解）：部署包根下分 `apps`（桌面应用）、`data`（每个 Agent 一个子目录）、
`npm`（CLI 程序本体落这里）、`cache`、`bin`（自己的脚本）、`local`。完整目录树见
`references/layout-principles.md` 第四节。

**为什么程序和数据要分开两个目录**：程序本体由包管理器决定落点（npm 的 `prefix`），
数据由各 Agent 自己的规则决定（环境变量或配置文件）。混在一起时，"升级装到了哪儿"和
"数据写到哪儿"会互相干扰。详见 `references/layout-principles.md`。

## Phase 1 —— 先建 junction 与环境变量

### 1.1 环境变量

决定"文件写到哪"的变量放**用户级环境变量**（进程启动时生效），不要写进项目级设置——
CLI 会直接丢弃并告警。变量清单见 `assets/env-vars.md`。

### 1.2 junction（先改名备份，再建链接）

junction 是**路径重定向**：程序照旧往老路径写，文件实际落在目标盘。

```powershell
Rename-Item -LiteralPath "$env:USERPROFILE\.claude" -NewName ".claude.bak-<日期>"   # 先改名备份
cmd /c mklink /J "$env:USERPROFILE\.claude" "$env:Data\Claude"                     # 再建链接
```

junction 不合并目录：目标里已有内容时，老路径那份仍留在原处。所以**先建链接再安装**。

### 1.3 关掉占用目录的程序【人工】

junction 会**改名**原目录，被占用的目录改名会报「拒绝访问」。VS Code、JetBrains 全家、
桌面客户端、正在跑的 Agent 会话都要先完全退出——这一步要人来操作，脚本应停下来提醒。

## Phase 2 —— 装工具链与 Agent

- **CLI 类 Agent**（Claude Code / Codex / Gemini / OpenCode / grok / dsh…）都是 npm 包，
  装到哪儿由 **npm 全局目录**决定：`.npmrc` 的 `prefix` 与 `NPM_CONFIG_PREFIX` 写同一个值。

- **桌面应用**由安装器决定，**装的时候就要选路径**；装完才发现落在系统盘，要么卸载重装，
  要么把用户数据搬到目标盘再留 junction。
- **不是 npm 包的**自带安装目录变量，装之前设好。

细节见 `references/install-agents.md`。

## Phase 3 —— 接 claude-mem

### 3.1 装与修

claude-mem 的钩子在某些 Claude Code 版本上不生效（钩子配置里用了不被支持的 `args` 字段，
命令被当无参调用）。装完必跑三件事——修钩子形式、恢复凭据、把 `settings.json` 里不能丢的键补回去：
`python <skill>/scripts/claude-mem-hooks-fix.py`（钩子改成命令字符串形式）、`claude-mem-env-restore.py`（观察器凭据写回 `.env`）、`claude-mem-settings-restore.py`（向量函数名、wrapper 路径、检索阈值）。

### 3.2 观察器凭据（最容易误诊的一处）

观察器要把会话转成记忆，得能调模型。走第三方网关时，凭据写在 claude-mem 数据目录的 `.env`：

```text
ANTHROPIC_BASE_URL=<网关地址>
ANTHROPIC_AUTH_TOKEN=<token>
```

**网关会轮换 token，而 `.env` 不会跟着变**。症状是钩子报「无法认证观察器」并让你 `/login`——
**那条提示是通用文案，走网关的人没有 Anthropic 账号，`/login` 解决不了任何事**。
真实错误在日志里，是 `401 invalid api key`。

先体检，再修：

```powershell
pwsh -File <skill>/scripts/claude-mem-gateway-check.ps1
python <skill>/scripts/claude-mem-env-restore.py   # 把 CLI 的现行凭据抄回 .env
npx claude-mem restart
```

### 3.3 逐个 Agent 接入

**能不能写入（捕获会话）**和**能不能检索（读中央库）**是两件事——
有些客户端没有钩子，就只能读不能写。逐个 Agent 的接入方式、产物路径与写法见
`references/claude-mem.md` 第五节。

### 3.4 中文向量与阈值

内置的向量模型是英文模型，中文语料下基本搜不准；有 OpenAI 兼容的 embeddings 端点就换掉它。
换完必须**重建 collection**（维度变了），源数据在 SQLite 里，worker 会自动回填。
检索阈值 `CLAUDE_MEM_SEARCH_MAX_DISTANCE` 定在 0.6 附近，换向量模型后要重新标定。
（细节与六个坑见 `references/claude-mem.md` 第六节）

## Phase 4 —— 划清记忆分工

| | 内容 | 载体 | 理由 |
| --- | --- | --- | --- |
| 知识层 | 事实、决策、踩过的坑、跨项目经验 | **claude-mem** | 只有它能跨 Agent 检索 |
| 规矩层 | 我是谁、我不做什么、我的硬约束 | **各 Agent 自己的记忆文件** | 必须确定性读到，语义召回会漏 |

桥是**每个 Agent 的记忆文件顶部写一行指针**。**不要把硬约束放进 claude-mem**：
阈值之上它可能召回不全，而规矩漏一条就可能出事。详见 `references/memory-architecture.md`。

## Phase 5 —— 机器人与资产库

- **在目标盘创建机器人**：家目录的根固定在 `%USERPROFILE%\.orca`，命令行与环境变量都改不了——创建之前先把它做成指向目标盘的 junction，之后每建一个都直接落盘。步骤、界面与命令的分工、重建流程见 `references/bot-setup.md`。
- **一个机器人一个工作区**：folder 型项目就地运行、没有 per-bot 隔离，共用会让写入互相覆盖、记忆落进同一个命名空间。每个机器人一个专属目录；**绑定与删除只能走界面**。
- **生图资产库按机器人隔离**：面板是全局的、做不到自动隔离；但命令行与 MCP 入口可以按进程指定库目录，机器人读只看到自己的、写只落到自己的，全局指针留给人用。方案、脚本与体检见 `references/asset-library.md`。

## Checkpoint 验收 —— 体检脚本全绿才算完

`pwsh -File <skill>/scripts/env-health-check.ps1` 检查 junction 指向、环境变量、钩子配置里有没有指向已搬走目录的旧路径、
claude-mem 的 worker 与凭据指纹、记忆库在不在长、文档引用的脚本还在不在。退出码 0 = 没有 FAIL 项。

## 常见误用

四类最常踩的：装完还是往系统盘写、观察器不写记忆、某个 Agent 从没被捕获、换个 Agent 就失忆。
现象与改法见 `references/troubleshooting.md`。

## 相关资源

| 文件 | 何时读 | 内容 |
| --- | --- | --- |
| `references/layout-principles.md` | Phase 0 | 四层保障模型、目录标准、junction 顺序、搬不动的东西 |
| `references/install-agents.md` | Phase 2 | 工具链、npm 全局目录、桌面应用、IDE 插件、验收 |
| `references/claude-mem.md` | Phase 3 | 接入全流程、逐个 Agent 的产物、向量模型、阈值 |
| `references/memory-architecture.md` | Phase 4 | 两层分工、桥怎么搭、覆盖缺口、成本与边界 |
| `references/troubleshooting.md` | 出问题时 | 按症状查原因与修法 |
| `references/bot-setup.md` | Phase 5 | 在目标盘创建机器人、界面与命令的分工、一个机器人一个工作区、重建流程、验收 |
| `references/asset-library.md` | Phase 5 | 插件的约束、读写隔离方案、面板规矩、落地清单、体检、做不到的 |
| `assets/*.md` | Phase 1 | `env-vars` 环境变量清单模板；`junction-checklist` junction 清单与建法 |
| `scripts/*.ps1` | 验收时 / 观察器异常时 | `env-health-check` 查布局与记忆库；`claude-mem-gateway-check` 查网关凭据（只出指纹，不出明文）；`asset-isolation-check` 查资产库隔离 |
| `scripts/asset-*.mjs` | 机器人读写资产库时 | `asset-lib` 按 `--root` 查图、登记图片；`asset-mcp-launch` 给机器人起一个只看得见自己库的 MCP 实例 |
| `manifest.json` | 需要被其它工具识别时 | 机器可读清单：名称、版本、分类、兼容性、分发模型、资源 |
