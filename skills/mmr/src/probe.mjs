/**
 * 可插拔的额度查询器。
 *
 * 为什么要留这个口子：MiniMax 官方是否提供「查询剩余额度 / 下次重置时刻」的接口，
 * 目前没有核实到公开文档。与其把一个可能不存在的端点写死进工具（一旦写错，
 * 整个工具就废了），不如留一个配置项：有确切信息的人填上就能用，没有就退回
 * 本地滚动窗口推算。
 *
 * 两种形态：
 *   { "type": "command", "cmd": "my-quota-cli --json" }
 *   { "type": "http", "url": "https://...", "headers": { "Authorization": "Bearer ..." } }
 *
 * 返回的 JSON 里找这些字段之一：resetAt / reset_at / resetAtMs / remainingMs
 */
import { exec } from 'node:child_process';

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

export async function probeQuota(config, { timeoutMs = 15000 } = {}) {
  const probe = config.quotaProbe;
  if (!probe) return null;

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
        return resetAt ? { resetAt, raw: json } : null;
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
      return resetAt ? { resetAt, raw: json } : null;
    }
  } catch (err) {
    // 探测器失败不该拖垮主流程——退回本地推算就行。
    return { error: err.message };
  }
  return null;
}
