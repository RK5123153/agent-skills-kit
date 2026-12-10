# project-docs 技能

## 这是什么

`project-docs` 为软件项目建立并维护一套 `docs/` 文档体系：根 README 做门面，
`docs/` 按二级目录分类（架构 / 技术栈 / API / 操作手册，另有可选的 ADR、开发指南、路线图），
`docs/README.md` 是唯一索引，且与磁盘上的文件保持双向一一对应。

它**不是模板集合**，而是一套约定加两个确定性脚本：目录契约、五条写作原则、
一个索引同步器、一个校验脚本。

本技能不携带任何项目专属的事实。它讲的是**方法** —— 怎么判断一份东西值不值得写成文档、
怎么让生成物保持诚实、怎么让不再描述现状的文档体面退场 —— 而不是关于某个具体仓库的结论。

## 核心想法

- **能生成的一律生成。** API 参考、目录树、依赖清单、配置项表 —— 全部由确定性脚本产出。
  手写只留给脚本生成不了的东西：**为什么**这么设计、坑在哪、边界是什么。
- **索引是唯一入口。** `docs/README.md` 与磁盘双向一一对应，由脚本保证，不靠人自觉。
  会漂移的索引比没有索引更糟：读者点进去是 404，然后怀疑整棵树都不可靠。
- **文档只描述现状。** 现在是什么、怎么用、为什么这么设计。
  不写变更计划、不写执行日志 —— 那些是 git 的活。
- **生成物与手写物分离。** 源在手写目录，产物在 `generated/`，
  每个产物带 `source-hash`，校验脚本据此分辨「源改了」与「有人手改了产物」。
- **过期即删。** 不再描述现实的文档直接删；git 历史已经完整记录了它。
  唯一的例外是 ADR：决策记录回答「为什么当初这么选」，这个问题永不过期。

## 工作流

```text
Phase 1  体检
  1.1  每份文档还描述现状吗
  1.2  保留 / 更新 / 删除 / 转 ADR
  ▼
[Checkpoint 处置]   ← 删除不可逆，必须拿到明确确认
  ▼
Phase 2  搭结构
  2.1  定子目录集合（核心四件，其余按需）
  2.2  各目录首版 —— 能生成的先跑生成器
  ▼
Phase 3  建索引
  3.1  手写「目录说明」一节
  3.2  跑 sync_index.py 生成文件索引表
  ▼
Phase 4  接生成
  4.1  API 文档配置（按技术栈选工具，见 references/api-docs.md）
  4.2  其它生成物：目录树、依赖清单、配置项表
  ▼
Phase 5  校验
  5.1  check_docs.py 必须全绿
  ▼
[Checkpoint 交付]   ← 汇报体系形状、哪些是生成物、删了什么
```

## 交付物

| 文件 | 作用 |
| --- | --- |
| `SKILL.md` | agent 执行的工作流 |
| `references/structure.md` | 目录契约：每个子目录放什么、不放什么 |
| `references/principles.md` | 五条原则，每条配反例 |
| `references/api-docs.md` | API 文档怎么配：各技术栈的 OpenAPI 工具对照表、零框架的做法、渲染器、规范放哪 |
| `references/artifacts.md` | 生成物通则：哪些该生成、标记格式、校验、什么时候不该生成 |
| `references/indexing.md` | 索引格式、`summary` 约定、链接规则 |
| `assets/index-template.md` | `docs/README.md` 骨架 |
| `assets/doc-templates/*.md` | 各子目录骨架（架构、技术栈、API、手册、ADR） |
| `scripts/sync_index.py` | 从磁盘事实重生成索引表 |
| `scripts/check_docs.py` | 校验索引/链接/生成物 |

两个脚本都是纯标准库 —— 不用装任何依赖。

## 快速开始

```bash
# 1. 体检现有 docs/，产出处置清单
# 2. 按 assets/ 铺结构
# 3. 建索引
python skills/project-docs/scripts/sync_index.py <项目根>

# 4. 校验（接进 CI）
python skills/project-docs/scripts/check_docs.py <项目根>
```

## 资源索引

| 文件 | 何时读 | 内容 |
| --- | --- | --- |
| `references/structure.md` | Phase 2 | 目录契约、命名规范、职责边界、什么永远不该进 `docs/` |
| `references/principles.md` | Phase 1 | 五条原则与正反例 |
| `references/api-docs.md` | Phase 4 | 各栈 OpenAPI 工具、零框架的做法、渲染器、规范放哪 |
| `references/artifacts.md` | Phase 4 | 哪些该生成、标记格式、新鲜度校验 |
| `references/indexing.md` | Phase 3 | 索引布局、`summary` 约定、链接规则、校验项 |
| `scripts/sync_index.py` | Phase 3 | 从磁盘重生成索引表 |
| `scripts/check_docs.py` | Phase 5 | 十项检查：索引双向一致、目录说明、summary、链接、生成物哈希 |
