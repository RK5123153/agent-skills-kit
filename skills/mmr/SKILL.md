---
name: mmr
description: 当 Claude Code 因额度耗尽（MiniMax 5 小时窗口、429 insufficient balance、usage limit、额度不足）中断时，用 MiniMax 官方额度接口查到精确的窗口重置时刻，等待窗口重置并恢复同一会话继续执行。当出现 API Error 429、rate_limit_error、insufficient balance、"当前分组下无可用渠道"等报错，或用户说"额度用完了/配额没了/等额度重置/继续刚才的任务"时使用。
---

# mmr — 额度耗尽自动续跑

## 什么时候用

Claude Code 跑着跑着被额度打断，典型报错：

```text
API Error: 429 {"type":"error","error":{"type":"rate_limit_error","message":"insufficient balance"}}
当前套餐额度不足，请稍后再试
usage limit reached
```

**不要自己干等**，也不要用 sleep 硬扛。用 `mmr`，它会查清额度到底什么时候回来，然后恢复**同一个会话**。

## 怎么用

```bash
mmr resume                    # 恢复当前目录最近的会话，撞墙自动等+续跑
mmr resume --dry-run          # 先看会执行什么命令
mmr resume --session <id>     # 指定会话
mmr quota                     # 查当前 5 小时 / 周额度窗口还剩多少
mmr doctor                    # 环境体检：agent 装在哪、会话定位、实时额度
mmr learn                     # 最近一次失败被怎么判定的，要不要补识别规则
```

## 行为约定

- **额度耗尽** → 调 MiniMax 官方额度接口拿到**窗口的确切结束时刻**，等到那一刻再跑一次同一会话。
- **普通 429 / 网络抖动** → 先查额度：额度其实还剩很多 → 这是速率限制，短退避重试（5s→15s→45s→120s），不浪费几小时去等。
- **周额度也用尽** → 明说「5 小时窗口救不了，要等到周窗口重置」，并给出可选出路（升套餐 / 买 Credits / 换按量付费 key）。
- **认不出来的失败** → 停下并把原始输出交回；用 `mmr learn` 看判定，必要时补 `extraQuotaPatterns`。
- 任何时候 `Ctrl+C` 都能中断；**中断不丢会话**，重跑 `mmr resume` 会接上。

## 它是怎么知道重置时刻的

MiniMax M Plan 有官方额度接口，实测可用：

```text
GET {API 主机}/v1/token_plan/remains
Authorization: Bearer <M Plan API Key>
```

返回里 `end_time` 就是当前 5 小时窗口的结束时刻（epoch 毫秒）——**精确到秒，不用猜**。同时还有 `current_interval_remaining_percent`（5 小时窗口还剩百分之多少）和周窗口的对应字段。

工具自动从环境变量（`MINIMAX_API_KEY` / `ANTHROPIC_AUTH_TOKEN`）或 Claude Code 的 `settings.json` 里找到密钥，从 `ANTHROPIC_BASE_URL` 推出 API 主机。密钥不会写进 mmr 的配置文件，也不会被完整打印。

等待期间还会定期回查（默认 2 分钟一次）：额度提前放出来就立刻继续，不必死等到原定时刻。

## 续跑时先对齐进度

恢复后不要盲跑。先让 agent 自述断点：

> 继续之前中断的任务。第一步先输出：当前进度、已完成与未完成清单、最后一个失败点。确认断点后再动手，不要重做已完成的部分。

`mmr` 默认就用这段提示词，也可以用 `--prompt` 覆盖。

## 重要

- **别用 sleep 等待额度**：等待期间进程可能被杀掉，而 `mmr` 的状态与会话都由 Claude Code 落盘，重跑即可接上。
- **别自己重建会话**：session id 写在 `$CLAUDE_CONFIG_DIR/projects/<cwd编码>/<uuid>.jsonl` 里，`mmr` 会自动定位——优先当前目录，其次上级目录，最后才考虑全局（全局需要显式 `--allow-global` 同意，因为它可能属于别的项目）。
- **429 不等于额度耗尽**：MiniMax 官方明确说「额度上限」和「请求速率上限」是两回事。`mmr` 靠额度接口把两者分开。
- 额度接口查不到时（没有 M Plan 密钥、走的不是 MiniMax），退回本地滚动窗口估算（`windowMinutes`），精度会差一些但行为不变。
- 换供应商是另一条路（改 `ANTHROPIC_BASE_URL` / `ANTHROPIC_MODEL`），但**不能换供应商时**才必须等。
