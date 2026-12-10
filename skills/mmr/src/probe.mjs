/**
 * 额度查询器。
 *
 * 优先级：
 *   1. 用户配置的 quotaProbe —— 显式配置永远优先，尊重用户意图
 *   2. MiniMax M Plan 官方接口 —— /v1/token_plan/remains，能给出精确的窗口结束时刻
 *   3. 都没有 → 退回本地滚动窗口推算
 *
 * quotaProbe 是留给「不用 MiniMax、但自己知道额度接口在哪」的人：
 *   { "type": "command", "cmd": "my-quota-cli --json" }
 *   { "type": "http", "url": "https://...", "headers": { "Authorization": "Bearer ..." } }
 *
 * 返回的 JSON 里找这些字段之一：resetAt / reset_at / resetAtMs / remainingMs
 */
import { exec } from 'node:child_process';
import { resolveMiniMaxAuth, candidateQuotaUrls, probeTokenPlan } from './minimax.mjs';
import { log } from './logger.mjs';

function pickResetAt(obj) {
  if (!obj || typeof obj !== 'object') return null;
  const candidates = [
    obj.resetAt,
    obj.reset_at,
    obj.resetAtMs,
    obj.reset_at_ms,
    obj.nextResetAt,
    obj.next_reset_at,
    obj.data?.resetAt,
    obj.data?.reset_at,
  ];
  for (const c of candidates) {
    if (c === null || c === undefined) continue;
    if (typeof c === 'number' && Number.isFinite(c)) return c;
    const t = Date.parse(String(c));
    if (!Number.isNaN(t)) return t;
  }
  // remainingMs：剩余毫秒数 → 换算成重置时刻
  for (const k of ['remainingMs', 'remaining_ms', 'resetInMs']) {
    const v = obj?.[k] ?? obj?.data?.[k];
    if (typeof v === 'number' && Number.isFinite(v) && v > 0) return Date.now() + v;
  }
  return null;
}

function parseJsonLoose(text) {
  const t = String(text).trim();
  if (!t) return null;
  try {
    return JSON.parse(t);
  } catch {
    /* 退而求其次：从输出里捞第一个像 JSON 的片段 */
    const m = t.match(/\{[\s\S]*\}/);
    if (m) {
      try {
        return JSON.parse(m[0]);
      } catch {
        return null;
      }
    }
    return null;
  }
}

export async function probeQuota(config, { timeoutMs = 15000, now = Date.now() } = {}) {
  const probe = config.quotaProbe;

  // 自定义探测器优先。它给出结果就用它的；给不出（比如接口改了、字段改名了）
  // 就继续往下试 MiniMax 官方接口，而不是直接放弃。
  if (probe) {
    try {
      if (probe.type === 'http') {
        const ctrl = new AbortController();
        const timer = setTimeout(() => ctrl.abort(), timeoutMs);
        try {
          const res = await fetch(probe.url, {
            headers: probe.headers || {},
            signal: ctrl.signal,
          });
          const text = await res.text();
          const json = parseJsonLoose(text);
          const resetAt = pickResetAt(json);
          if (resetAt) return { resetAt, source: 'quota-probe', raw: json };
        } finally {
          clearTimeout(timer);
        }
      }

      if (probe.type === 'command') {
        const cmd = Array.isArray(probe.cmd) ? probe.cmd.join(' ') : String(probe.cmd);
        const out = await new Promise((resolve, reject) => {
          exec(cmd, { timeout: timeoutMs, maxBuffer: 1024 * 1024 }, (err, stdout, stderr) => {
            if (err) return reject(err);
            resolve(stdout || stderr || '');
          });
        });
        const json = parseJsonLoose(out);
        const resetAt = pickResetAt(json);
        if (resetAt) return { resetAt, source: 'quota-probe', raw: json };
      }
    } catch (err) {
      // 探测器失败不该拖垮主流程——继续试下面的官方接口，再不行就退回本地推算。
      log.debug(`自定义额度探测器失败：${err.message}`);
    }
  }

  // MiniMax 官方接口。
  const auth = resolveMiniMaxAuth(config);
  if (!auth.apiKey) return null;

  const result = await probeTokenPlan({
    apiKey: auth.apiKey,
    urls: candidateQuotaUrls(auth.baseUrl),
    timeoutMs: Math.min(timeoutMs, 12000),
    now,
  });
  if (!result.ok) {
    return { error: result.error?.message || '额度探测失败', auth };
  }
  return {
    resetAt: result.quota.resetAt,
    source: 'minimax-token-plan',
    quota: result.quota,
    raw: result.raw,
    url: result.url,
    auth,
  };
}
