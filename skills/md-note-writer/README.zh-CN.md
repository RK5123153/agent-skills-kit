# md-note-writer 技能

## 这是什么？

`md-note-writer` 是一项模型调用的能力：把一个主题、一批素材或一份参考文档，变成读者能照着做、能回头查的中文 Markdown 笔记。

它**不是模板合集**，而是「写作方法论 + 协作流程」：先定类型，再核验事实，按固定骨架起草，跑一遍确定性自检，最后交付。

技能里不含任何机器专属事实。它给的是**方法**（怎么探测环境、工具缺失时怎么降级），不是某台电脑的**结论**（本机有什么、没有什么）。因此换一台机器、换一个主题仍然适用。

## 核心理念

- **一条固定路径，不临场发挥。** 选类型 → 读总纲规范 → 按类型骨架起草 → 跑自检 → 交付，逐步不跳。
- **描述就是契约。** 模型只根据 frontmatter 的 `description` 判断是否启用，因此该字段必须写清触发说法、产出形态与边界。
- **渐进披露。** 常驻上下文里的只有描述；正文在命中后加载；`references/`、`assets/`、`scripts/` 只在正文指过去时才读。
- **能用规则判定的交给脚本。** 表格列数、标题与目录是否一一对应、锚点是否唯一、禁用词——这些交给脚本，不靠散文约束。
- **可移植优先。** 不写项目名、不写真实地址、不写死路径。

## 工作流

```text
Phase 1  定型（选类型 + 收敛范围）
  ▼
[Checkpoint 范围]   ← 仅在类型或边界确实含糊时停
  ▼
Phase 2  核验事实
  ▼
Phase 3  起草（类型骨架 + references/spec.md）
  ▼
Phase 4  自检（scripts/check_note.py 必须全绿）
  ▼
[Checkpoint 交付]  ← 必须停：交付了什么、验证了什么、什么没验证
  ▼
Phase 5  一句话交付说明
```

自检按可用能力降级：优先派独立 reviewer agent，其次 subagent，最后才是严格的逐项自查。铁律是**先修再报**——把没通过的清单当成结论交回去属于违规。

## 内含内容

| 路径 | 作用 |
| --- | --- |
| `SKILL.md` | 路由、阶段流程、检查点、自检协议、原则清单 |
| `references/spec.md` | 写作规范总纲：语言、目录结构、范围取舍、图表、表格、事实核验、交付自检 |
| `references/types/type-principle.md` | 原理剖析型的提示词与骨架 |
| `references/types/type-tutorial.md` | 上手教程型的提示词与骨架 |
| `references/types/type-deploy.md` | 部署编排型的提示词与骨架 |
| `references/types/type-reference.md` | 速查对照型的提示词与骨架 |
| `references/types/type-concept.md` | 概念梳理型的提示词与骨架 |
| `assets/templates/*.md` | 五类空白骨架，可直接改写 |
| `scripts/check_note.py` | 交付前确定性自检脚本，纯标准库 |
| `manifest.json` | 机器可读清单：名称、版本、分类、兼容性 |

## 快速上手

安装到任意支持技能目录的 agent：

```bash
cp -r md-note-writer ~/.claude/skills/          # Claude Code
cp -r md-note-writer .agents/skills/             # Cursor
cp -r md-note-writer .codex/skills/              # Codex CLI
cp -r md-note-writer .opencode/skills/           # OpenCode
```

装完重启 agent 让技能列表重建，然后用描述覆盖的说法去请求，例如「写一篇 Redis 持久化的学习笔记」。

校验已完成的笔记：

```bash
python <技能目录>/scripts/check_note.py <笔记.md>
```

## Reference Map

| 文件 | 何时读 | 内容 |
| --- | --- | --- |
| `references/spec.md` | Phase 1.2 与 Phase 3 必读 | 完整写作规范 |
| `references/types/type-*.md` | 定型之后 | 对应类型的提示词、骨架、图表要求与检查项 |
| `assets/templates/*.md` | Phase 3 起稿时 | 五类空白骨架 |
| `scripts/check_note.py` | Phase 4 必跑 | 交付前自检脚本 |

英文版见 `README.md`。

`manifest.json` 的 `homepage` 字段在技能发布到仓库后再填；本地安装时留空。
