# annotation-review

把两个模型的产物摆在一起评审——带两级标签、具体备注，以及一个确定性自检脚本。

分类：Quality / Annotation Review · 版本 1.4.6

## 它覆盖什么

A/B 对比评审：哪个更好、好在哪、差在哪。方法是**流程 + 标签体系 + 可复制的报告骨架 + 校验脚本**，
不绑定具体平台——换一套标签名也能用。

七个维度：综合满意度（必填）、指令理解与遵循、材料忠实与事实错误、计算与逻辑、专业与价值、
信息呈现、视觉美感。

## 亮点

- **先给整体判断** —— 整体结论独立给出，带入真实使用场景，不由维度加权推导。两者不一致本身就是一条发现。
- **平局是最后手段** —— 一张卡里"都好／都坏／跳过"合计最多 1 个；写平局之前先找差别：对着该维度的
  判据把两边各自的表现各列 1–2 条，只要有一边在任一判据上更好就选那一边，哪怕只是轻微优势。
- **判断标准写下来** —— 每处缺陷先分级（致命／实质／轻微），只有实质及以上才挂负向标签；单选还可以由
  "一边在判据上有具体优势"决定，平台没标签可挂时两边标签栏留空、优势写进备注；一处缺陷只勾一个标签。
- **两级标签** —— L1 是大类，L2 是具体表现；备注必须写到 L2，即"出在哪 + 怎么影响使用"。
- **三条分支写明白** —— 非平局两边都要写备注；平局双方都要写清各自表现；跳过要写原因。留空永远不是答案。
- **标签跟着结论走** —— 胜方不挂负向标签、败方不挂正向标签。这是最常见的低级错误，脚本会拦。
- **一个能拦机械错误的脚本** —— 标签贴反、整体与六维全反、两边备注一字不差、跨维度或跨题复制备注、
  备注只有"更专业"、整题没有分出高下、硬维度已分出高下整体却判平局、整体与多数维度不同向、
  一张卡里非结论选项超过 1 个。
- **对边界诚实** —— 脚本只查形式，不查事实。备注说得对不对、维度归类对不对、是不是抄的题目，仍要人看。

## 它不做什么

不做代码评审（用 `project-iteration`），不做项目文档体系（用 `project-docs`），
不做学习笔记（用 `md-note-writer`），也不对单个产物做润色改写。

## 里面有什么

| 文件 | 是什么 |
| --- | --- |
| `references/dimensions.md` | 七个维度的定义与两级标签全表 |
| `references/judgment.md` | 判断标准：缺陷分级、标签怎么贴、整体与三个硬维度怎么对齐 |
| `references/remarks.md` | 备注怎么写：三段式、好坏对照、六类禁忌 |
| `references/de-ai-tone.md` | 去 AI 味的可检查规则，落在 100–300 字短备注上 |
| `references/pitfalls.md` | 低级错误清单与交付前自检清单 |
| `references/platform-workflow.md` | 取题、核对原文原图、平台答题卡的真实结构与填法 |
| `assets/review-template.md` | 评审报告骨架，脚本按它的表格结构解析——内部起稿与报告模式校验用，不是交付格式 |
| `assets/card-example.json` | 答题卡样例数据 |
| `scripts/check_remarks.py` | 校验脚本，`--card` 还能校验答题卡数据 |
| `scripts/make_card.py` | 把答题卡 JSON 渲染成每个备注框带复制按钮的 HTML |

## 用起来

```bash
python scripts/check_remarks.py path/to/review.md     # 检查填好的报告
python scripts/check_remarks.py --selftest            # 跑内置的正例与反例
python scripts/check_remarks.py --card path/to/card.json   # 检查答题卡数据
python scripts/make_card.py path/to/card.json out.html     # 生成答题卡 HTML
```

从 `assets/review-template.md` 起稿，脚本按它的表格结构解析。
交付是内嵌在会话里的 HTML 答题卡（`::orca-visual`），页面文件生成到会话临时目录，
不用另外打开文件。

## 相关

[SKILL.md](./SKILL.md) · [English](./README.md)
