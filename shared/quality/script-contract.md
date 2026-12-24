# 校验脚本接口契约

仓库里所有"检查类"脚本都按这一套写，`scripts/check_all.py` 按这套调用它们。

---

## 一、接口

```text
用法    python scripts/check_<x>.py [路径...]
退出码  0 = 全部通过；非 0 = 有 ERROR
输出    ERROR: <文件>:<行号>: <说明>
        WARN: <文件>:<行号>: <说明>
```

三条要求：

1. **纯标准库**。不装第三方包也能跑——技能要能在任何机器上直接用。
2. **路径是参数**。脚本不写死机器专属路径；默认从环境变量或 `~` 推导，也允许显式传参。
3. **只读**。检查脚本不改任何东西；要修的地方写进输出里，由人或 agent 去改。

---

## 二、输出格式

```text
ERROR: skills/agent-env/SKILL.md:142: 表格列数不一致（表头 3 列，本行 2 列）
WARN:  skills/agent-env/SKILL.md:1: frontmatter.description 超过 600 字符
```

- 每条一行，**先说位置，再说问题**——agent 要能直接跳到那一行。
- `ERROR` = 违反约定，必须修；`WARN` = 值得看一眼，不拦。
- 脚本结尾给一行汇总：`检查了 N 个文件：X 错 Y 警`。

---

## 三、两层分工

| 层 | 谁负责 | 管什么 |
| --- | --- | --- |
| **通用结构校验** | `scripts/check_skills.py` | 元信息一致性、标题层级、表格列数、代码围栏、相对链接、锚点唯一、SKILL.md 体量 |
| **领域校验** | 各技能自带 `scripts/check_*.py` | 只管自己产物的专属规范（笔记写作规范、文档索引一致性、对齐产物结构、环境体检） |

**不要把领域校验当通用校验用**。曾经有一次把"中文学习笔记的写作规范"校验器套到全仓库 Markdown 上，
结果是把项目文档按笔记规范改了一遍——那不是缺陷，是规范用错了地方。

---

## 四、命名与位置

| | 约定 |
| --- | --- |
| 仓库级 | `scripts/check_<主题>.py`（`check_skills.py`、`check_all.py`） |
| 技能级 | `skills/<技能名>/scripts/check_<产物>.py` |
| 可执行脚本 | `scripts/<动作>.ps1` / `.py`（体检、修复、迁移），文件名用动词开头 |

校验脚本叫 `check_*`，动作脚本用动词（`env-health-check.ps1` 属于动作脚本，装进技能包里）。

---

## 五、写一个校验脚本的最小骨架

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一句话说明这个脚本查什么、为什么需要它。"""

import os
import sys

errors = []


def err(path, line, msg):
    errors.append("%s:%s: %s" % (path, line, msg))


def main(paths):
    for path in paths:
        if not os.path.exists(path):
            err(path, 0, "文件不存在")
            continue
        # ... 逐条检查
        pass
    for e in errors:
        print("ERROR: " + e)
    print("检查了 %d 个文件：%d 错" % (len(paths), len(errors)))
    return 1 if errors else 0


if __name__ == "__main__":
    args = sys.argv[1:] or ["."]
    sys.exit(main(args))
```

---

## 六、PowerShell 脚本的额外约定

- **带 UTF-8 BOM**。Windows PowerShell 5.1 按 ANSI 读无 BOM 的 `.ps1`，中文会乱码并报语法错。
- **参数化路径**。`param([string]$ConfigDir)`，默认值从环境变量或 `~` 推导。
- **退出码有意义**。0 = 通过，非 0 = 有问题，方便 CI 判定。
- **不打印密钥**。涉及 token 的检查只输出长度与哈希指纹。
