# 技能清单字段定义（manifest.json）

仓库里每个技能的 `manifest.json` 是**元信息的唯一来源**。字段固定如下。

```json
{
  "name": "agent-env",
  "version": "1.0.0",
  "category": "Developer Tools / Agent Environment",
  "description": "一句给机器读的说明：这个技能做什么、什么时候用。",
  "compat": ["claude-code", "cursor", "codex-cli", "opencode"],
  "distribution": "self-contained",
  "resources": {
    "references": ["references/xxx.md"],
    "assets": ["assets/xxx.md"],
    "scripts": ["scripts/xxx.py"]
  }
}
```

| 字段 | 必填 | 说明 |
| --- | --- | --- |
| `name` | ✅ | 必须与目录名一致；也是发布 tag 的前缀 |
| `version` | ✅ | **技能版本的唯一来源**；带 `package.json` 的技能必须与 npm 包版本一致 |
| `category` | ✅ | `大类 / 小类`，与根 README 的区块一致 |
| `description` | ✅ | 机器读的一句话；与 `SKILL.md` frontmatter 的 description **语言可以不同**（frontmatter 面向模型用中文、manifest 面向工具用英文是允许的），但两者都必须存在、都要说清"这个技能做什么、什么时候用" |
| `compat` | ✅ | **声称**兼容的 agent |
| `verified` | ✅ | **实测过**的 agent，必须是 `compat` 的子集。两者分开，是因为"格式上应该能跑"和"真的跑过"不是一回事 |
| `distribution` | ✅ | `self-contained`（整个目录随包分发）或 `cli-backed`（只发 SKILL.md 与 manifest.json，CLI 走 npm） |
| `resources` | ✅ | 随包资源的清单；**列出的文件必须存在**，校验脚本会查 |

## `compat` 与 `verified` 的区别

`compat` 是**声称**，`verified` 是**实测**。

SKILL.md 的格式本身是可移植的（复制目录到对应 agent 的技能目录就能用），所以声称兼容四个 agent 是合理的；
但"真的在每个 agent 上装过、跑过一遍"是另一回事——那需要真的装、真的跑。

把两者混在一个字段里，读者就没法判断哪些是保证、哪些是推断。分开写，校验器就能守住
"`verified` 必须是 `compat` 的子集"这条底线。

## 发布状态：`release-state.json`

仓库根有一份 `release-state.json`（入库），记录每个技能**已经发布到哪一版**：

```json
{
  "agent-env": {"published": null, "tag": null, "url": null},
  "md-note-writer": {"published": "1.0.0", "tag": "md-note-writer-v1.0.0", "url": "..."}
}
```

- `published` 为 `null` = 还没发布过，根 README 的下载位应该还是未替换的 `<!-- download:<技能名> -->` 标记
- `release.py` 打包成功后自动更新它
- 校验器强制三处一致：**已发布版本 ≤ 仓库版本**、根 README（中英）的下载链接指向 `tag` 记录里的那个

为什么要有它：过去"仓库领先于发布"只藏在链接里——读者点下去拿到的是旧版，维护者也看不出来。
把它变成结构化的一处记录，落后就成了显式的一行状态。

## 为什么要有 `distribution`

以前靠"目录里有没有 `package.json`"隐式判断分发模型。那种约定有两个问题：
工具读不到、也没人校验——有人给自包含技能顺手加一个 `package.json`，
安装行为就变了，而且没有任何报错。写进 manifest 之后，它就是机器可读的。

## 新增技能的检查清单

1. 建 `skills/<技能名>/` 目录。
2. 写 `SKILL.md`（**路由器，不是手册**，≤200 行，见 `shared/quality/skill-md-template.md`）。
3. 写 `manifest.json`（字段照上面）。
4. 自包含技能再写 `README.md`（英文）与 `README.zh-CN.md`（中文）。
5. 细节放 `references/`，模板放 `assets/`，检查脚本放 `scripts/`。
6. 在 `.claude-plugin/marketplace.json` 里加一个插件包（name 与 source）。
7. 在根 `README.md` 与 `README.zh-CN.md` 各加一个技能区块，并填**选择地图**那一行。
8. 跑 `npm run check`，0 错 0 警再提交。
9. 发布：`python scripts/release.py`（版本号先 bump，同版本号不会被打第二次）。
