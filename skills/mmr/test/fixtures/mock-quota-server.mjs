/**
 * 假的 MiniMax 额度接口，用来端到端验证「拿官方接口的精确恢复时刻」这条链路。
 *
 * 用法: node mock-quota-server.mjs <模式> <恢复时刻距现在的毫秒数>
 *   模式 exhausted —— 5 小时窗口额度用尽
 *   模式 available —— 额度充足
 *
 * 启动后把 base URL 打到 stdout（形如 http://127.0.0.1:53421），
 * 然后一直服务直到被杀掉。
 */
import { createServer } from 'node:http';

const mode = process.argv[2] || 'available';
const endOffsetMs = Number(process.argv[3] || 2000);

const server = createServer((req, res) => {
  if (!req.url.startsWith('/v1/token_plan/remains')) {
    res.writeHead(404, { 'content-type': 'application/json' });
    res.end(JSON.stringify({ error: 'not found' }));
    return;
  }
  const now = Date.now();
  const exhausted = mode === 'exhausted';
  const body = {
    model_remains: [
      {
        start_time: now - 60 * 60 * 1000,
        end_time: now + endOffsetMs,
        remains_time: endOffsetMs,
        current_interval_total_count: 0,
        current_interval_usage_count: 0,
        model_name: 'general',
        current_weekly_total_count: 0,
        current_weekly_usage_count: 0,
        weekly_start_time: now - 60 * 60 * 1000,
        weekly_end_time: now + 7 * 24 * 60 * 60 * 1000,
        weekly_remains_time: 7 * 24 * 60 * 60 * 1000,
        current_interval_status: exhausted ? 0 : 1,
        current_interval_remaining_percent: exhausted ? 0 : 97,
        current_weekly_status: 1,
        current_weekly_remaining_percent: 95,
      },
    ],
    base_resp: { status_code: 0, status_msg: 'success' },
  };
  res.writeHead(200, { 'content-type': 'application/json' });
  res.end(JSON.stringify(body));
});

server.listen(0, '127.0.0.1', () => {
  const { port } = server.address();
  process.stdout.write(`http://127.0.0.1:${port}\n`);
});
