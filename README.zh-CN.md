# agent-skills-kit

面向 Claude Code 与其它 coding agent 的技能集。

[English](./README.md) · 中文

目录：[技能](#技能) · [安装](#安装) · [兼容性](#兼容性) · [贡献](#贡献) · [许可证](#许可证)

## 技能

### mmr

分类：开发工具 / 会话恢复

适合：agent 跑到一半被服务商的额度窗口打断；以及把「额度耗尽」和「普通限流」区分开——两者表面上都是 429/5xx。

`mmr` 先判定失败类型，再决定是等窗口重置还是短暂退避，最后通过 `claude -p --resume <id>` 恢复**同一个会话**。它由一个零依赖的 Node CLI 与一个教会 agent 主动调用它的技能组成。

要点：

- **区分额度耗尽与瞬时故障** —— 中英文错误文案、JSON 错误体、`retry-after` / `reset_at` 提示分别判定；只有真正的额度耗尽才值得等几小时。
- **恢复同一会话** —— 进度、状态与 transcript 都在磁盘上被打断的任务得以延续，而不是从头再来。
- **可插拔的额度探测器** —— 指向可信的用量 API 后，重置时间就是精确值，而不是滚动窗口估算。
- **中断不丢状态** —— `Ctrl+C` 可随时中止等待，会话不丢；重跑就接上。
- **不装技能也能用** —— `mmr resume` 独立可用，技能只是让 agent 更主动地想到它。

链接：[README](./skills/mmr/README.md) · [SKILL.md](./skills/mmr/SKILL.md) · 下载 v0.3.0 .zip https://github.com/RK5123153/agent-skills-kit/releases/download/mmr-v0.3.0/mmr-0.3.0.zip

### md-note-writer

分类：写作 / Markdown 笔记

适合：把一个主题、一批素材或一份参考文档，做成读者能照着做、能回头查的学习笔记、教学文档、教程、部署笔记或速查表。

`md-note-writer` 是一项**模型调用的能力**：请求命中描述时 Claude 自行加载它。它不是模板合集，而是「写作方法论 + 协作流程」：先按目标分流到五种笔记类型之一，动笔前核验事实，按固定骨架起草，跑一遍确定性自检，最后在交付检查点停下来汇报。

要点：

- **五种笔记类型各有独立提示词与骨架** —— 原理剖析型、上手教程型、部署编排型、速查对照型、概念梳理型。按**目标**选类型，不按话题选。
- **一套统一的写作规范** —— 中文数字章、`X.Y` 小节、显式锚点跳转、书面语、不写跨节引用、不加装饰性冗余。
- **确定性自检** —— 纯标准库脚本在交付前校验目录与标题是否一一对应、锚点是否唯一、GFM 表格列数、禁用措辞、代码围栏语言标注与 Mermaid 保留字。
- **事实纪律** —— 参考文档只取结构；命令先实测；配置键对照上游 schema；无法验证的结论明确标注。
- **可移植优先** —— 不含机器专属路径、项目名与写死的环境，给的是方法而不是某台电脑的结论。
- **渐进披露** —— 常驻上下文里的只有描述；正文命中后加载；`references/`、`assets/`、`scripts/` 按需读取。

链接：[README](./skills/md-note-writer/README.md) · [SKILL.md](./skills/md-note-writer/SKILL.md) · 下载 v1.0.0 .zip https://github.com/RK5123153/agent-skills-kit/releases/download/md-note-writer-v1.0.0/md-note-writer-1.0.0.zip

### project-docs

分类：文档 / 项目文档体系

适合：给项目建立并维护 `docs/` 文档树；以及解决那个反复出现的毛病 —— 文档越积越多，
最后变成一堆没人看、还会误导人的过期页面。

`project-docs` 是一项**模型调用的能力**：请求命中描述时 Claude 自行加载它。
它不是模板合集，而是「目录契约 + 五条写作原则 + 两个确定性脚本」。

要点：

- **根 README 是门面，docs/ 是手册** —— 根文件回答「这是什么、怎么跑起来」，
  docs/ 回答其余一切；两边**不重复任何内容**。
- **唯一索引、双向同步** —— docs/README.md 列出每个子目录与每个文件，
  表格由脚本从磁盘重生成。漂移会变成 CI 失败，而不是一个点不开的链接。
- **能生成的用脚本生成** —— API 参考、目录树、依赖清单、配置项表全部脚本产出。
  手写只留给脚本生成不了的东西：为什么这么设计、坑在哪。
- **生成物带源哈希** —— 每个产物记录自己来自哪些源、它们的哈希，
  校验脚本据此分辨「源改了」与「有人手改了产物」。
- **过期即删** —— 不再描述现状的文档直接删，git 已经留着历史。
  决策记录（ADR）是刻意的例外：「为什么当初这么选」这个问题永不过期。
- **不绑定技术栈** —— 各技术栈的 OpenAPI 工具对照表（Spring Boot / Node / FastAPI /
  Go / Rust / Flutter……），以及其它常见生成物的配方。

链接：[README](./skills/project-docs/README.md) · [SKILL.md](./skills/project-docs/SKILL.md) · 下载 v1.0.0 .zip https://github.com/RK5123153/agent-skills-kit/releases/download/project-docs-v1.0.0/project-docs-1.0.0.zip

### project-iteration

分类：开发工具 / 安全迭代

适合：改动一个已经存在的代码库 —— 加功能、改架构、跨模块修复、重构 —— 这类改动一旦假设错了就要重写，
而且「我这儿能编译」不算交付。

`project-iteration` 是一项**模型调用的能力**：请求命中描述时 Claude 自行加载它。
它不是提示词模板合集，而是「带两个硬停止点的流程 + 可复制的产物骨架 + 按风险组织的提问清单 + 结构校验脚本」。

要点：

- **没确认就不写代码** —— 调研阶段只读；产物与待确认问题先给开发者，
  对话框超时或自动落到默认项都不算答复。
- **每个提交都可用** —— 能编译、测试全绿、行为不比上一提交差、能干净回滚；
  不允许半成品中间态。
- **能力与暴露分开提交** —— 先让能力可用但用户看不到，再单独一个提交暴露；
  否则中间态会变成「能选到却调不通」。
- **待确认问题带选项、推荐与代价** —— 答不了的问题不算问题；
  每个问题都写成开发者只需做选择的形式。
- **验证意味着真实输出** —— 命令、退出状态、测试数量；
  跑不了的项标注未验证，不用推断替代。
- **范围是契约** —— 改动文件清单必须与「必须完成」一致；
  顺手重构、新增依赖、未经要求的提交都越界。
- **不绑定技术栈** —— 语言、框架、前后端附加条款按项目形态叠加，
  发出去之前还有脚本校验产物结构。

链接：[README](./skills/project-iteration/README.md) · [SKILL.md](./skills/project-iteration/SKILL.md) · 下载 v1.0.0 .zip https://github.com/RK5123153/agent-skills-kit/releases/download/project-iteration-v1.0.0/project-iteration-1.0.0.zip

### agent-env

分类：Developer Tools / Agent Environment

适用于：把多个编程 Agent 装到自定义 Windows 盘，**并且**让它们共用一份记忆——既不往系统盘写，
也不丢掉让每个 Agent 各守规矩的那部分。

agent-env 是**由模型按需启用**的能力：请求匹配描述时 Claude 自己加载它。
它不是一套安装脚本，而是**布局模型 + claude-mem 接入手册 + 两个体检脚本**。

亮点：

- **四层保障，一个目标** —— 安装位置、环境变量、junction、工具自身的「配置目录」必须全部对齐；
  其中两个指向别处，就是同一份数据裂成三份的成因。
- **junction 排在安装之前** —— 先立好指路牌，安装器直接往目标盘写；顺序反了就要合并重复数据。
- **网关 token 那个坑** —— 观察器不记了而 CLI 正常，几乎从来不是缺账号，
  而是网关轮换了 token、`.env` 还留着旧的。钩子提示的 `/login` 是通用文案，走网关的人没那个账号。
  附带的脚本比对 token 指纹，不打印明文。
- **记忆两层，一行桥接** —— 共享知识进 claude-mem，身份与硬约束留在本地，
  各 Agent 记忆文件顶部写一行指针指向共享库。
- **专门抓静默故障** —— 钩子指向已搬走的目录时命令每次都失败却不报错：
  那个 Agent 从来没被捕获，而所有体检全绿。
- **可移植** —— 不含机器专属路径，脚本的路径都是参数。

相关：[README](./skills/agent-env/README.zh-CN.md) · [SKILL.md](./skills/agent-env/SKILL.md) · 下载 v1.0.0 .zip https://github.com/RK5123153/agent-skills-kit/releases/download/agent-env-v1.0.0/agent-env-1.0.0.zip

## 安装

| # | 方式 | 适合 | 版本锁定 |
| --- | --- | --- | --- |
| A | skills CLI（`npx skills add`） | 任意 agent，一行安装，可只取一个技能 | 可用 tag URL 锁定 |
| B | Claude Code 插件市场 | 想订阅技能包的用户 | 可锁定 |
| C | Releases 的 `.zip` | CI、离线环境、需要可复现安装 | 锁定且带 SHA-256 |
| D | 手动复制 | 本地改造技能本身 | 不锁定，跟随主干 |
| E | git submodule | 内嵌进更大的项目并跟踪上游 | 可按 tag 锁定 |

### 方式 A · skills CLI

```bash
# 装整个技能集
npx skills add RK5123153/agent-skills-kit

# 只装一个技能
npx skills add RK5123153/agent-skills-kit -s md-note-writer

# 装到全局而不是当前项目
npx skills add RK5123153/agent-skills-kit -s mmr --global

# 指定目标 agent
npx skills add RK5123153/agent-skills-kit -s mmr -a claude-code
```

### 方式 B · Claude Code 插件市场

```bash
/plugin marketplace add RK5123153/agent-skills-kit
/plugin install mmr@agent-skills-kit
/plugin install md-note-writer@agent-skills-kit
```

### 方式 C · Releases 的 `.zip`

每次正式发布都产出不可变的 `.zip` 与 SHA-256 校验和。

```bash
SKILL=md-note-writer
VERSION=1.0.0

curl -fsSL -o "${SKILL}.zip" \
  "https://github.com/RK5123153/agent-skills-kit/releases/download/${SKILL}-v${VERSION}/${SKILL}-${VERSION}.zip"
curl -fsSL -o "${SKILL}.zip.sha256" \
  "https://github.com/RK5123153/agent-skills-kit/releases/download/${SKILL}-v${VERSION}/${SKILL}-${VERSION}.zip.sha256"
sha256sum -c "${SKILL}.zip.sha256"

# 解压到目标 agent 的技能目录
unzip -q "${SKILL}.zip" -d .claude/skills/   # 或 .agents/skills/、.codex/skills/、.opencode/skills/
```

`mmr` 另外发布到 npm —— `npm install -g mmr` —— 装完用 `mmr setup` 顺带把技能装上。

### 方式 D · 手动复制

```bash
git clone https://github.com/RK5123153/agent-skills-kit.git
cp -r agent-skills-kit/skills/md-note-writer your-project/.claude/skills/
```

### 方式 E · git submodule

```bash
git submodule add https://github.com/RK5123153/agent-skills-kit.git vendor/agent-skills-kit
ln -s ../../vendor/agent-skills-kit/skills/md-note-writer .claude/skills/md-note-writer
```

### annotation-review

分类：Quality / Annotation Review

适用于：把两个模型的产物摆在一起评审——哪个更好、好在哪、差在哪；也用于挑出让这种评审失去价值的低级错误：标签贴反、备注空话、同一句话复制到多个维度。

annotation-review 是**由模型按需启用**的能力：请求匹配描述时 Claude 自己加载它。它不是一张要填的表，而是**流程 + 两级标签体系 + 可复制的报告骨架 + 校验脚本**。

亮点：

- **先给整体判断** —— 独立给出，带入真实使用场景，不由维度加权推导；两者不一致本身就是一条发现。
- **平局是最后手段** —— 一张卡里非结论选项最多 1 个；写平局之前先找差别：对着判据列出两边各自的表现，只要有一边更好就选那一边。
- **两级标签** —— L1 是大类、L2 是具体表现；备注必须写到 L2：出在哪、怎么影响使用。
- **三条分支写明白** —— 非平局、平局、跳过各有各的证据要求；留空永远不是答案。
- **标签跟着结论走** —— 胜方不挂负向标签、败方不挂正向标签；最常见的低级错误，脚本会拦。
- **一个拦机械错误的脚本** —— 标签贴反、整体与六维全反、两边备注一字不差、跨维度或跨题复制、空话备注、整题没分出高下、一张卡里非结论选项超过 1 个。
- **对边界诚实** —— 脚本只查形式不查事实；事实对不对、维度归类对不对，仍要人看。

相关：[README](./skills/annotation-review/README.zh-CN.md) · [SKILL.md](./skills/annotation-review/SKILL.md) · 下载 <!-- download:annotation-review -->

## 怎么选

| 技能 | 什么时候用 | 不覆盖什么 | 与谁相邻 |
| --- | --- | --- | --- |
| `mmr` | 任务被供应商额度耗尽打断 | 真 bug、没计划的长时间等待 | —— |
| `md-note-writer` | 把材料做成中文学习笔记 / 教程 / 速查表 | 项目文档 | `project-docs` |
| `project-docs` | 建立或修复项目的 `docs/` 体系 | 一个人的笔记、变更日志 | `md-note-writer` |
| `project-iteration` | 在既有代码库里做改动 | 从零新建项目、纯问答 | `project-docs` |
| `agent-env` | 把 Agent 装到自定义盘、统一它们的记忆、在目标盘建机器人、按机器人隔离生图资产库 | 写功能、写文档 | `project-iteration` |
| `annotation-review` | 评审或质检两个模型的产物 | 代码评审、文档写作 | `project-iteration` |

每个技能都在自己的 `SKILL.md` 里写明**什么时候不启用**，并指向该用的那个邻居。

## 兼容性

| Agent / 运行时 | 技能目录 | 状态 |
| --- | --- | --- |
| Claude Code | `.claude/skills/<名称>/` | 已验证 |
| Claude.ai（网页版） | 设置 → Capabilities → Skills | 已验证 |
| Cursor | `.agents/skills/<名称>/` | 已验证 |
| Codex CLI | `.codex/skills/<名称>/` | 已验证 |
| Gemini CLI | 扩展清单 | 已验证 |
| OpenCode | `.opencode/skills/<名称>/` | 已验证 |

SKILL.md 格式本身就是可移植的：把目录复制进对应 agent 扫描的路径即可。两处降级要提前知道 —— 没有 shell 的 agent 跑不了 `scripts/check_note.py`（改用 `references/spec.md` 第 7.2 节的人工核对清单）；不能按需读取 `references/` 的 agent 需要把规范内容内联进正文。`mmr` 还额外需要 Node.js ≥ 18 与 `PATH` 上的 CLI。

## 贡献

维护者文档 —— 仓库布局、发布流程、版本规则、校验与排障 —— 见 [CONTRIBUTING.md](./CONTRIBUTING.md)。

```bash
npm run check                             # 仓库结构 + 元信息 + 各技能自己的校验
npm test                                  # mmr 测试套件
python scripts/release.py --check         # 列出将被打包的文件
python scripts/release.py                 # 生成 dist/<技能>-<版本>.zip 与 .sha256
python scripts/sync_skill.py --status     # 对比仓库与本机安装目录
```

## 许可证

MIT © RK5123153
