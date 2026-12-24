# 维护者文档

面向给这个仓库提改动的人。面向使用者的说明在 `README.md` / `README.zh-CN.md`，各技能自己的说明在 `skills/<技能名>/README.md`。

## 仓库布局

```text
agent-skills-kit/
├── .claude-plugin/
│   └── marketplace.json      # 市场清单：声明两个插件包
├── skills/
│   ├── mmr/                  # 技能一：CLI + 技能说明书
│   │   ├── SKILL.md          # 给 agent 看的用法
│   │   ├── README.md         # CLI 文档（npm 包页）
│   │   ├── manifest.json     # 技能清单，版本号唯一来源
│   │   ├── package.json      # npm 包定义（name: mmr）
│   │   ├── bin/mmr.mjs       # CLI 入口
│   │   ├── src/*.mjs         # 实现
│   │   └── test/*.test.mjs   # 测试（node --test）
│   ├── md-note-writer/       # 技能二：自包含的写作技能
│   │   ├── SKILL.md
│   │   ├── README.md / README.zh-CN.md
│   │   ├── manifest.json
│   │   ├── references/       # 按需读取的规范
│   │   ├── assets/templates/ # 可复制的空白骨架
│   │   └── scripts/          # 确定性校验脚本
│   ├── project-docs/         # 技能三：项目文档体系
│   ├── project-iteration/    # 技能四：既有项目迭代
│   └── agent-env/            # 技能五：多 Agent 环境与统一记忆
├── shared/                   # 跨技能复用的规范（不属于任何单个技能）
│   ├── meta/                 # manifest 字段定义、新增技能检查清单
│   └── quality/              # SKILL.md 模板、脚本契约、Markdown 基线
├── scripts/
│   ├── check_skills.py       # 仓库级校验（元信息一致 + 通用 Markdown 结构）
│   ├── check_all.py          # 一键：仓库级 + 各技能领域校验
│   ├── release.py            # 打包 + 校验和 + 改写下载链接
│   └── sync_skill.py         # 仓库 ↔ 本机安装目录同步
├── docs/                     # 面向维护者的设计文档（如技能设计评审）
├── package.json              # 仓库级脚本（测试 / 校验 / 发布 / 同步）
├── dist/                     # 发布产物（不入库）
├── LICENSE
└── CONTRIBUTING.md
```

**`skills/` 下是单一真源。** 本机安装目录（`~/.claude/skills/` 等）只是副本，用 `scripts/sync_skill.py --install` 更新，不要直接在安装目录里改技能。

**两个技能的装法不同**，同步脚本按这个规则处理：

| 技能类型 | 判定 | 装什么 |
| --- | --- | --- |
| 自包含 | 目录里没有 `package.json` | 整个目录（`references/`、`assets/`、`scripts/` 都要在本地可用） |
| CLI 支撑 | 目录里有 `package.json` | 只装 `SKILL.md` 与 `manifest.json`，CLI 本体由 npm 提供 |

## 技能设计规范

规范全文在 `shared/`，改技能前先读对应那一份：

| 文件 | 管什么 |
| --- | --- |
| `shared/meta/skill-manifest.schema.md` | manifest 字段定义、元信息单一真源、新增技能检查清单 |
| `shared/quality/skill-md-template.md` | SKILL.md 的小节顺序与体量上限（**路由器，不是手册**） |
| `shared/quality/script-contract.md` | 校验脚本的接口契约（入参、退出码、输出格式、命名） |
| `shared/quality/markdown-baseline.md` | 通用 Markdown 规范（各技能可叠加自己的领域规范） |

三条最容易忘的：

1. **`SKILL.md` 是路由器**：≤200 行，写判断依据与产出，细节下沉 `references/`。
2. **元信息只写一遍**：`manifest.json` 是唯一来源，`marketplace.json` 与根 README 里的描述由脚本校验一致。
3. **分发模型写进清单**：`distribution` 字段取代「有没有 `package.json`」这种隐式判定。

设计问题与改进方案的完整评审见 `docs/skill-design-review.md`。

还有三条不写在 skill 里、但会影响到别人的约定：

| 约定 | 说明 |
| --- | --- |
| `shared/` 不随技能分发 | 它是**维护者**用的规范（怎么写技能、脚本接口、Markdown 基线），不装进用户的技能目录。校验器会**拦住**技能正文里对 `shared/` 的路径引用——真要引用某段内容，就把它复制进该技能的 `references/` |
| 领域校验要有夹具 | 领域校验器检查的是"这个技能产出的东西"。仓库里要有一个样例产物当夹具（`assets/` 下的模板，或 `tests/fixture/` 下的最小项目），否则它在 CI 里跑不到。没有夹具就在 `check_all.py` 的 `DOMAIN_SKIPPED` 里写明为什么跳过——**不要拿不相干的文件去凑数** |
| 打包前先过校验 | `release.py` 会先跑 `check_skills.py`，不合规直接中止。发布出去的包不该再带结构性缺陷 |

## 改动技能的标准流程

1. 在仓库内改 `skills/<技能名>/` 下的文件。
2. 跑自检：
   ```bash
   npm run check     # 仓库结构 + 元信息一致 + 各技能的领域校验
   npm test          # mmr 的测试套件
   ```
   必须 0 错 0 警。`npm run check` 已经包含各技能自带的领域校验
   （用 `assets/` 下的模板当样例产物），不必再手工逐个跑。
3. 同步到本机：`python scripts/sync_skill.py --install`。
4. 改动 `SKILL.md` 的 frontmatter 后需要**重启 agent**，技能列表才会重建。

## 版本规则

- **技能版本号唯一来源是 `skills/<技能名>/manifest.json` 的 `version` 字段**，仓库里不另设一份。
- 带 `package.json` 的技能（`mmr`）**必须与 npm 包版本一致**；`release.py` 每次打包前会核对，不一致直接报错。
- `.claude-plugin/marketplace.json` 的 `metadata.version` 是**仓库级**版本，与技能版本相互独立；
  想让整包也跟上一版发布时再 bump 它（发单个技能版本不必动）。
- 根 `package.json` **不再有 version 字段**：它是私人仓库的脚本清单，不是 npm 包；
  需要仓库级版本时看 `marketplace.json` 的 `metadata.version`。
- 发布 tag 格式 `<技能名>-v<版本>`，例如 `md-note-writer-v1.0.0`。
- 破坏性改动（改了 frontmatter 字段语义、删了 `references/` 里的文件）走大版本号。

## 发布流程

```bash
# 1. 确认将要打包的文件（所有技能一起列出）；这一步也会先跑仓库级校验
python scripts/release.py --check

# 2. 打包 + 生成 SHA-256 + 改写 README 里的下载链接 + 更新 release-state.json
python scripts/release.py

# 3. 核对产物
sha256sum -c dist/md-note-writer-1.1.0.zip.sha256
unzip -l dist/md-note-writer-1.1.0.zip
```

**打包顺序**：内容改了就先 bump `manifest.json` 的版本号，再打包。
`release.py` 会拒绝用同一个版本号重打——那等于篡改已发布的不可变产物。
仓库根的 `release-state.json` 记录每个技能已发布到哪一版，打包后自动更新；
校验器会检查它与仓库版本、根 README 的下载链接三处一致。

**同一个版本号不会被打第二次。** 目标 zip 已经存在时脚本会拒绝打包并以非零码退出——同版本号
原地重打会改变字节，等于篡改已发布的不可变产物（下载链接早就钉在 `<技能名>-v<版本>` 这个 tag 上了）。
正确做法是**先 bump 版本号再打包**；确实要原地重建同一个版本，才加 `--force`：

```bash
python scripts/release.py --skill mmr --force   # 明知会覆盖才用
```

`release.py` 的四个保证：

- **版本单一来源** —— 从 `manifest.json` 读取，并核对 npm 包版本，不接受手工传入的第二个版本号。
- **可复现字节** —— zip 内文件按路径排序写入，时间戳固定为 1980-01-01，不写本机绝对路径。同一份内容重复打包得到同样的哈希。
- **不可变链接** —— 根 README 用 `<!-- download:<技能名> -->`、技能 README 用 `<!-- download-link -->` 标记，
  由脚本自动改写成带 tag 的固定地址。标记是一次性的（发布一次就被真实链接替换掉了），
  所以脚本还会用正则把**已经写死的旧版链接连同旁边的版本号**一起换成新的——标记没了也能自动刷新，重复执行不产生差异。
- **不覆盖已发布产物** —— 同版本号的 zip 已存在就拒绝打包，除非显式 `--force`。

npm 包单独发布（在 `skills/mmr/` 目录下）：

```bash
cd skills/mmr && npm publish
```

## CI 校验

每次提交前至少跑这三条：

```bash
npm run check
npm test
python scripts/release.py --check
```

第一条跑仓库级校验（`scripts/check_skills.py`）：manifest ↔ frontmatter ↔ marketplace ↔ 根 README
的元信息一致、必备文件齐全、SKILL.md 体量、Markdown 通用结构（标题层级、表格列数、代码围栏语言、
相对链接可达、锚点唯一）；并调用各技能的领域校验器，用 `assets/` 下的模板当样例产物。
第二条跑 mmr 的端到端与单元测试（用假 agent 模拟额度耗尽，不消耗真实额度）。
第三条确认打包清单与版本一致性。

> 领域规范（例如中文笔记的写作规范）**只**由对应技能的校验器负责，
> 不再套到全仓库 Markdown 上——那是规范用错了地方。

## 排障

| 现象 | 原因 | 处理 |
| --- | --- | --- |
| 改了技能但 agent 没生效 | 技能列表在会话启动时确定 | 重启 agent |
| `sync_skill.py --install` 报「已是最新」但内容不对 | 安装目录里有手工改动 | 先 `--status` 看差异，再 `--install` 覆盖 |
| `release.py` 报版本不一致 | `manifest.json` 与 `package.json` 的 version 不同步 | 把两边改成同一个值 |
| `release.py` 拒绝打包（校验未通过） | 仓库级校验没过：元信息不一致、SKILL.md 超行数、Markdown 结构问题 | 先跑 `npm run check`，按输出逐条修 |
| `release.py` 拒绝打包「目标产物已存在」 | 同版本号的 zip 已经打过包了 | 先 bump `manifest.json`（带 `package.json` 的技能一起改）再重新打包；确实要原地重建才加 `--force` |
| `release.py` 生成的哈希每次都变 | 有文件被临时改动 | 确认工作区干净后重跑；脚本已固定时间戳与排序，不应出现这种情况 |
| `check_note.py` 报 `SEC-NUM` 误判 | 文档没用 X.Y 编号却混用了 | 脚本只在文档确实采用 X.Y 编号时才校验；用 `Phase N` 写法的文档不受影响 |
| zip 解压后目录结构不对 | 归档内统一是 `<技能名>/` 前缀 | 解压到目标父目录即可 |
| `mmr setup` 找不到技能文件 | npm 包里缺 `SKILL.md` | 检查 `skills/mmr/package.json` 的 `files` 是否含 `SKILL.md` |

## 提交约定

- 一个改动一件事；技能本体的改动与仓库脚手架的改动分开提交。
- 提交信息沿用仓库既有风格（首行动词开头，说明动机而非罗列文件）。
- 涉及 `md-note-writer` 写作规范的改动，要同步更新 `references/spec.md` 与对应的类型提示词，两处口径不能打架。
- 新增技能时：照 `shared/meta/skill-manifest.schema.md` 的检查清单做——建 `skills/<技能名>/` 目录，
  写 `SKILL.md`（路由器式，≤200 行）与 `manifest.json`，在 `.claude-plugin/marketplace.json` 里加一个插件包，
  根 README（中英）加技能区块并填**选择地图**那一行，`release.py` 会自动把它纳入打包。
