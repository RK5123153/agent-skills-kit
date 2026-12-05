/**
 * 假 agent，用来端到端验证「额度耗尽 → 等待 → 恢复同一会话」这条链路。
 * 用法: node mock-agent.mjs <计数文件> <失败次数>
 */
import { readFileSync, writeFileSync, existsSync } from 'node:fs';

const counterPath = process.argv[2];
const failTimes = Number(process.argv[3] || 1);

let n = 0;
if (existsSync(counterPath)) {
  n = Number(readFileSync(counterPath, 'utf8')) || 0;
}
n += 1;
writeFileSync(counterPath, String(n));

if (n <= failTimes) {
  // 模拟 MiniMax 额度耗尽时的真实返回形态：HTTP 429 + JSON 错误体
  process.stderr.write(
    'API Error: 429 {"type":"error","error":{"type":"rate_limit_error",' +
      '"message":"insufficient balance: 您的额度不足，请在额度窗口重置后重试"}}\n'
  );
  process.exit(1);
}

process.stdout.write(`AGENT_OK round=${n}\n`);
process.exit(0);
