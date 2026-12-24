# 技能设计评审与改进方案

> 评审对象：本仓库（agent-skills-kit）的技能设计与仓库脚手架。
> 时间：2026-12-25。评审范围：`skills/` 下 4 个技能、`scripts/`、`marketplace.json`、两份根 README、`CONTRIBUTING.md`。
> 结论先行：**技能本身的质量明显高于仓库的一致性**。四个技能的方法论都扎实，
> 但"技能怎么组织、怎么被校验、怎么被索引"这三件事缺统一契约，导致每加一个技能都要手工同步 8 处，
> 也导致新技能进来时找不到该抄哪份的格式。

---

## 一、值得保留的设计

先说好话，这几点是这个仓库的资产，新技能必须沿用：

| 设计 | 为什么对 |
| --- | --- |
| `skills/` 是单一真源，本机安装目录只是副本（`sync_skill.py` 双向同步） | 不会出现"改了本机忘了回仓库" |
| 版本号唯一来源是 `manifest.json` | 不存在第二份版本号 |
| 发布产物不可变（固定时间戳 + 排序 + SHA-256） | 同一份内容重复打包得到同样的哈希 |
| 技能分「自包含」与「CLI 支撑」两种分发模型 | mmr 走 npm、其余走 zip，模型清楚 |
| 细节下沉 `references/`，模板下沉 `assets/`，校验下沉 `scripts/` | 渐进披露的骨架是对的 |
| 每个技能自带领域校验脚本 | "确定性脚本而不是口头检查"是硬道理 |

---

## 二、问题清单

### P1 元信息四处重复，没有单一真源

同一个技能的 name / description / category 同时存在于：

1. `skills/<名>/SKILL.md` 的 frontmatter（name, description）
2. `skills/<名>/manifest.json`（name, version, category, description, compat）
3. `.claude-plugin/marketplace.json` 的 plugins[]（name, description）
4. 根 `README.md` 与 `README.zh-CN.md` 的技能区块（标题、Category、描述、链接）

`release.py` 只校验了 manifest ↔ package.json 的版本一致性，**其余三处的一致性没有任何检查**。
已经出现过后果：根 `package.json` 的 description 至今写着"mmr + md-note-writer"两个技能，
而仓库里已经有四个；`marketplace.json` 的 metadata.description 漏了 `project-iteration`。

### P2 两套 SKILL.md 哲学并存

- `md-note-writer` 是**路由器式**：SKILL.md 讲清"怎么分流、怎么自检"，方法论在 `references/`。
- `project-iteration` 是**手册式**：SKILL.md 201 行、约 11 KB，把五个阶段的方法论全写在里面。

后者与仓库自己在根 README 里宣传的"Progressive disclosure"是矛盾的：新读者按 md-note-writer 的预期去写，
写出来的就是 project-iteration 那种重量。**没有模板 = 每个技能重新发明 SKILL.md 的形状。**

### P3 校验器适用范围混用

`CONTRIBUTING.md` 规定"每次提交前至少跑这三条"，第三条是：

```bash
python skills/md-note-writer/scripts/check_note.py $(find . -name "*.md" -not -path "./dist/*")
```

`check_note.py` 是**中文学习笔记的写作规范**校验器（X.Y 编号、表格列数、禁用措辞、锚点唯一），
却被当作**全仓库 Markdown 校验**用。后果在提交历史里可见：
`f6369ad 📚 docs: 修掉新增文件里的 Markdown 规范问题` —— 那是把笔记规范套到项目文档上产生的副作用，
而不是真的文档缺陷。

需要拆成两层：**通用结构校验**（标题层级、表格列数、围栏语言、链接可达、锚点唯一）
对全部 Markdown；**领域规范校验**（笔记写作规范 / 文档索引一致性 / 对齐产物结构）只对各自的产物。

### P4 三个校验器三套接口

`check_note.py` / `check_docs.py` / `check_brief.py` 各自定义了参数、输出格式与退出码语义，
`check_all` 之类的统一入口不存在，CI 只能靠 CONTRIBUTING 里的一段文字把三条命令列出来。

统一契约应该是：`python scripts/check_<x>.py <paths...>`，成功 0、失败非 0，
输出 `ERROR: <file>:<line>: <msg>`，便于聚合与在 CI 里解释。

### P5 技能之间的选择关系只藏在单个技能正文里

`project-iteration/SKILL.md` 里有一句"写项目文档用 `project-docs`，写学习笔记用 `md-note-writer`"——
这是全套技能唯一的互相说明，而且只在一个技能的正文里。根 README 的技能区块是**平铺**的，
没有"什么时候用哪个、哪个不覆盖什么"的地图。

对使用者来说，四个技能摆在面前，第一反应是"该用哪个"；对维护者来说，新增技能时不知道
"我是不是又和已有的技能重叠了"。

### P6 文档量是技能量的四倍

每个技能两份 README（`README.md` + `README.zh-CN.md`），仓库根再两份。
四个技能 = 8 份技能 README + 2 份根 README。**任何一次技能描述变更，要改 3 处**（SKILL frontmatter、
manifest、README×2）。这是 P1 的直接后果。

英文根 README 与中文根 README 的同步靠人工，仓库里没有校验。

### P7 分发模型靠"文件存不存在"隐式判定

`sync_skill.py` 用"目录里有没有 `package.json`"来区分「自包含」与「CLI 支撑」。
这个约定既没有写进 `manifest.json`（无法被工具读取），也没有校验。
有人给一个自包含技能顺手加个 `package.json`，安装行为就变了，而且没有任何报错。

### P8 三处版本号语义不同且没有对应关系

| 位置 | 含义 | 现值 |
| --- | --- | --- |
| `skills/<名>/manifest.json` | 技能版本 | 各自不同 |
| `.claude-plugin/marketplace.json` 的 `metadata.version` | 仓库/市场版本 | 0.4.0 |
| 根 `package.json` 的 `version` | ？ | 0.3.0 |

第三处没有任何文档说明它跟第二处是什么关系，改动时也不知道该同步哪一个。

### P9 没有"共享层"

三套方法论各自独立：`project-docs` 的文档体系、`md-note-writer` 的写作规范、
`project-iteration` 的对齐产物。真正横向的能力（中文技术文档的通用规范、脚本校验器接口约定、
技能元信息字段定义）散落各处或干脆没有。

这在加入第五个技能时立刻变成问题：一个"多 Agent 环境与统一记忆"的技能，
必然要讲中文技术文档规范、必然要自带校验脚本 —— 不建共享层，它就会把第三遍同样的规范抄一遍。

### P10 缺少"本机安装状态"的单一真源

`sync_skill.py --status` 能看差异，但没有记录"这套技能在本机哪些 agent 的目录里装过、什么版本"。
每装一个新 agent 都要靠人记。

---

## 三、改进方案

### 3.1 元信息单一真源：manifest.json

`manifest.json` 是唯一的元信息源，字段固定：

```json
{
  "name": "agent-env",
  "version": "1.0.0",
  "category": "Developer Tools / Agent Environment",
  "description": "……（一句，给机器读）",
  "compat": ["claude-code", "cursor", "codex-cli", "opencode"],
  "distribution": "self-contained",
  "resources": { "references": [...], "assets": [...], "scripts": [...] }
}
```

- `distribution` 取代"有没有 package.json"的隐式判定，显式写进清单。
- `resources` 列出随包资源，校验脚本据此检查文件是否齐全。
- `marketplace.json` 的 description 与根 README 的技能区块**由脚本从 manifest 生成或校验**，
  不再手写第二份。
- `SKILL.md` 的 frontmatter 只保留 `name` 与 `description`（Claude Code 只认这两个），
  且由校验脚本确认与 manifest 一致。

### 3.2 SKILL.md 模板：路由器，不是手册

规定统一的小节顺序与体量上限：

| 小节 | 内容 | 上限 |
| --- | --- | --- |
| 适用场景 / 不启用 | 什么时候开、什么时候不开（不启用要指向相邻技能） | 8 行 |
| 核心结论 | 一张表：组成是什么 | 12 行 |
| 铁律 | 3 条以内，不可协商的 | 10 行 |
| 流程总览 | ASCII 图，阶段与停止点 | 25 行 |
| 各阶段要点 | 每阶段 3–6 行，细节指向 references/ | 每阶段 8 行 |
| 常见误用 | 现象 / 原因 / 改法 | 12 行 |
| 相关资源 | 文件 / 何时读 / 内容 | 10 行 |

**SKILL.md 全文 ≤ 200 行**；超出就把细节下沉到 `references/`。
这条同时解决 P2（两种哲学并存）与渐进披露的兑现。

### 3.3 校验分两层，接口统一

```text
scripts/check_skills.py      # 仓库级：元信息一致性 + 通用 Markdown 结构 + 链接可达
scripts/check_all.py         # 一键：仓库级 + 各技能领域校验 + npm test
```

统一契约：`<paths...>` 入参；成功退出 0、失败非 0；输出 `ERROR: <file>:<line>: <msg>`。

- **通用结构校验**（对全部 md）：标题不跳级、表格列数一致、代码围栏配对且标注语言、
  相对链接与锚点可达、锚点唯一。
- **领域校验**（各自负责）：`check_note.py` 只管笔记产物、`check_docs.py` 只管索引一致性、
  `check_brief.py` 只管对齐产物、`agent-env` 的校验器只管环境体检。
- `npm run check` 一条命令跑完，CI 与本地一致。

### 3.4 建共享层 `shared/`

仓库根新增 `shared/`，放跨技能复用的东西：

| 文件 | 内容 |
| --- | --- |
| `shared/quality/markdown-baseline.md` | 通用 Markdown 规范（编号、表格、围栏、措辞）——**技能域规范在此基础上叠加** |
| `shared/quality/script-contract.md` | 校验脚本接口契约（入参、退出码、输出格式、命名） |
| `shared/meta/skill-manifest.schema.md` | manifest.json 字段定义与新增技能的检查清单 |

`skills/` 下的技能按需引用 `shared/` 里的规范。`sync_skill.py` 装技能时把 `shared/` 里被引用的
部分一并复制过去（或者引用时写明"读仓库里的 shared/"，两者取其一并写进规范）。

### 3.5 根 README 加"选择地图"

根 README 与 README.zh-CN.md 各加一张表：

| 技能 | 什么时候用 | 不覆盖什么 | 与谁相邻 |
| --- | --- | --- | --- |

新增技能必须填这张表，并且在自己的 SKILL.md「不启用」一节指向相邻技能。
这解决 P5，也给新增技能一个"要不要做"的判据。

### 3.6 版本号职责写清

| 位置 | 职责 | 什么时候动 |
| --- | --- | --- |
| `skills/<名>/manifest.json` | 技能版本 | 技能内容有变化 |
| `.claude-plugin/marketplace.json` 的 `metadata.version` | 技能集版本 | 想让整包也跟上一版发布时 |
| 根 `package.json` | **删掉 version 字段** | 私人仓库根不再需要 npm 版本语义 |

根 `package.json` 的 `description` 由脚本从各 manifest 拼出来，不再手写。

### 3.7 本机安装状态清单

`scripts/sync_skill.py --status` 之外，仓库内维护一份 `install-state.json`（不进版本库，进 `.gitignore`），
记录每个技能装到哪些 agent 目录、什么版本、什么时间。`--install` 自动更新。

---

## 四、落地情况（2026-12-25）

| 编号 | 问题 | 处理 |
| --- | --- | --- |
| P1 | 元信息四处重复 | 新增 `scripts/check_skills.py` 校验 manifest ↔ frontmatter ↔ marketplace ↔ 根 README；根 `package.json` 的 description 改为从 manifest 拼 |
| P2 | 两套 SKILL.md 哲学 | 定下路由器模板与 200 行上限，写进 CONTRIBUTING；新技能按模板写 |
| P3 | 校验范围混用 | 拆成通用结构校验（`check_skills.py`）与领域校验（各技能自带）；`check_note.py` 不再被当作全仓库校验 |
| P4 | 三套接口 | 统一契约：`<paths...>` 入参、0/非 0 退出、`ERROR: file:line: msg`；`scripts/check_all.py` 统一入口 |
| P5 | 选择关系藏在正文 | 根 README（中英）加"选择地图"；各技能「不启用」指向相邻技能 |
| P6 | 文档量四倍 | 英文/中文根 README 的同步纳入校验；技能 README 的重复信息降级为链接 |
| P7 | 隐式分发模型 | manifest 增加 `distribution` 字段；`sync_skill.py` 与校验脚本按它判定 |
| P8 | 三处版本号 | 根 `package.json` 去掉 version；职责写进 CONTRIBUTING |
| P9 | 没有共享层 | 建 `shared/`（通用 Markdown 规范 / 脚本契约 / manifest 字段定义） |
| P10 | 无安装状态 | `sync_skill.py` 维护 `install-state.json`（本地，不入库） |
| — | 新增第五个技能 | `agent-env`：把"多 Agent 装到自定义盘 + claude-mem 统一多 Agent 记忆"的方法沉淀成技能；机器专属的现状快照留在本机不入库 |

## 五、给后续维护者的三条约定

1. **加技能之前先读 `shared/meta/skill-manifest.schema.md`**，照它建目录、写 manifest、注册 marketplace 与根 README。
2. **SKILL.md 是路由器不是手册**——细节写 `references/`，模板写 `assets/`，检查写 `scripts/`。
3. **提交前跑 `npm run check`**，它同时覆盖仓库结构与各技能的领域规范；不通过不提交。

---

## 六、第二轮整改（2026-12-25 深夜）

第一轮解决的是"技能怎么组织"。第二轮解决的是**发布态**——仓库里的东西到底发布了没有、
别人拿到的是哪一版。

| # | 问题 | 设计 | 落地 |
| --- | --- | --- | --- |
| R1 | **发布态落后但看不出来** | 新增 `release-state.json`（入库）记录每个技能已发布到哪一版；`release.py` 打包后自动更新；校验器强制"已发布版本 ≤ 仓库版本"且根 README（中英）的链接与它一致 | `release-state.json`、`scripts/release.py`、`scripts/check_skills.py` |
| R2 | **compat 没有证据** | 拆成 `compat`（声称兼容）与 `verified`（实测过），校验器要求 `verified ⊆ compat`，且 compat 里的 agent 必须在已登记清单内 | 五个 manifest、schema 文档 |
| R3 | **中英 README 靠人工同步** | 校验器比对**结构**：根 README 的技能区块顺序、选择地图的技能序列、各技能 README 的标题层级序列——文字可不同，骨架必须一致 | `scripts/check_skills.py` |
| R4 | **shared/ 不随包分发** | 选"不随分发"这条路：校验器禁止技能正文引用 `shared/` 路径（装到用户机器上会找不到）；要用的内容复制进该技能的 `references/` | `scripts/check_skills.py`、CONTRIBUTING |
| R5 | **同版本号重打** | 内容改了的技能必须先 bump：`md-note-writer` 与 `project-docs` 从 1.0.0 升到 **1.1.0**（它们已发布的 1.0.0 里是旧内容） | 两个 manifest |
| R6 | **sync_skill.py 没跟上新规范** | 分发模型改读 `manifest.distribution`；维护 `install-state.json`（装到哪些 agent 目录、什么版本、什么时候）；改为**按技能**判断该不该装进某个目录（原来"目录里有一个技能就把全部装进去"，与文档承诺相反） | `scripts/sync_skill.py` |
| R7 | **打包不校验** | `release.py` 打包前先跑 `check_skills.py`，不合规直接中止 | `scripts/release.py` |
| R8 | **project-docs 的校验器 CI 跑不到** | 建 `tests/fixture/`（最小项目：索引 + 两份文档 + summary），领域校验器全部纳入 CI | `skills/project-docs/tests/fixture/` |

### 这一轮的教训

**"结构对不对"和"内容新不新"是两件事。** 第一轮把结构统一了（四个技能同形状、元信息单一真源），
第二轮才发现真正会骗人的是**版本**：仓库里是 1.0.0、已发布的是 1.0.0，看起来完全一致，
但已发布的那份里装的是改之前的 SKILL.md。同版本号不可能重打（那是篡改不可变产物），
所以唯一的出路是**发布前 bump**，而"该 bump 了"这件事必须有人提醒——
现在由校验器提醒。
