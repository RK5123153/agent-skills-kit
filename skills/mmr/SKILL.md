---
name: mmr
description: 当 Claude Code 因额度耗尽（MiniMax 5 小时窗口、429 insufficient balance、usage limit、额度不足）中断时，自动等待窗口重置并恢复同一会话继续执行。当出现 API Error 429、rate_limit_error、insufficient balance、"当前分组下无可用渠道"等报错，或用户说"额度用完了/配额没了/等额度重置/继续刚才的任务"时使用。
---

# mmr — 额度耗尽自动续跑

## 什么时候用

Claude Code 跑着跑着被额度打断，典型报错：

```text
API Error: 429 {"type":"error","error":{"type":"rate_limit_error","message":"insufficient balance"}}
当前套餐额度不足，请稍后再试
usage limit reached
```

**不要自己干等**，也不要用 sleep 硬扛。用 `mmr`，它会等窗口重置并恢复**同一个会话**。

## 怎么用

```bash
mmr resume                    # 恢复当前目录最近的会话，撞墙自动等+续跑
mmr resume --dry-run          # 先看会执行什么命令
mmr resume --session <id>     # 指定会话
mmr doctor                    # 环境体检：agent 装在哪、会话定位、额度窗口
mmr learn                     # 最近一次失败被怎么判定的，要不要补识别规则
```

## 行为约定

- **额度耗尽** → 等到窗口重置再跑一次同一会话；等待时长会打印出来。
- **普通 429 / 网络抖动** → 短退避重试（5s→15s→45s→120s），不浪费额度等待。
- **认不出来的失败** → 停下并把原始输出交回；用 `mmr learn` 看判定，必要时补 `extraQuotaPatterns`。
- 任何时候 `Ctrl+C` 都能中断；**中断不丢会话**，重跑 `mmr resume` 会接上。

## 续跑时先对齐进度

恢复后不要盲跑。先让 agent 自述断点：

> 继续之前中断的任务。第一步先输出：当前进度、已完成与未完成清单、最后一个失败点。确认断点后再动手，不要重做已完成的部分。

`mmr` 默认就用这段提示词，也可以用 `--prompt` 覆盖。

## 重要

- **别用 sleep 等待额度**：等待期间进程可能被杀掉，而 `mmr` 的状态与会话都由 Claude Code 落盘，重跑即可接上。
- **别自己重建会话**：session id 在 `$CLAUDE_CONFIG_DIR/projects/<cwd编码>/<uuid>.jsonl`，`mmr` 会自动定位。
- 额度窗口默认按 5 小时滚动窗口估算（`windowMinutes`）。若服务商是固定时钟点，用 `mmr config set windowMinutes` 对齐。
- 换供应商是另一条路（改 `ANTHROPIC_BASE_URL` / `ANTHROPIC_MODEL`），但**不能换供应商时**才必须等。
