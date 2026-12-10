/**
 * 重置时间推算。
 *
 * 优先级（从可信到兜底）：
 *   1. MiniMax 官方额度接口返回的窗口结束时刻 —— 精确到秒，不用猜
 *   2. quotaProbe 的返回值 —— 用户自己配的额度查询接口
 *   3. 错误体里的 reset_at / retry-after —— provider 直接告诉我们的
 *   4. 滚动窗口推算：lastSuccessAt + windowMinutes
 *   5. 兜底：now + windowMinutes
 *
 * 第 4 条要理解为什么用「最近一次成功」而不是「首次使用」：
 * 滚动窗口的额度从窗口内最早的请求开始释放，但我们只知道最近一次成功的时刻。
 * 用最近一次成功 + 整窗长度，等的是最保守的一刻——宁可多等十几分钟，
 * 也不要窗口还没松就醒来再撞一次墙（那会白白消耗一次重试机会）。
 * 有了官方接口就不需要这条了：它直接告诉我们窗口什么时候结束。
 */
import { parseTimestamp } from './detect.mjs';

/**
 * @param {object} o
 * @param {number} o.now                当前时间戳
 * @param {number} o.windowMinutes      额度窗口长度（分钟）
 * @param {number} o.bufferMinutes      窗口松了之后额外等的缓冲（分钟）
 * @param {number} o.maxWaitMinutes     单次等待上限（分钟）
 * @param {number|null} o.lastSuccessAt 最近一次成功的时间戳
 * @param {object|null} o.resetHint     { at, source }
 * @param {number|null} o.probeResetAt  quotaProbe 报告的重置时间戳
 * @param {object|null} o.quota         MiniMax 官方接口返回的额度结构
 * @param {number} o.minWaitSeconds     最短等待秒数（算出来的时刻已过去时的兜底）
 * @returns {{at:number, source:string, exceedsMaxWait:boolean, waitMs:number, reason?:string}}
 */
export function computeResetAt({
  now = Date.now(),
  windowMinutes = 300,
  bufferMinutes = 5,
  maxWaitMinutes = 360,
  minWaitSeconds = 30,
  lastSuccessAt = null,
  resetHint = null,
  probeResetAt = null,
  quota = null,
} = {}) {
  const windowMs = windowMinutes * 60 * 1000;
  const bufferMs = bufferMinutes * 60 * 1000;
  const maxWaitMs = maxWaitMinutes * 60 * 1000;

  let base;
  let source;
  let needBuffer = true;

  if (quota && quota.exhausted && quota.resetAt) {
    // 官方给的窗口结束时刻是权威的，只补一点点缓冲防止卡在边界上。
    base = quota.resetAt;
    source = quota.blockedBy === 'weekly' ? 'minimax-weekly-window' : 'minimax-5h-window';
    needBuffer = false;
  } else if (quota && quota.exhausted === false) {
    // 额度其实还有 → 这次 429 是速率限制，不是额度耗尽。
    // 不该等几小时，几秒后重试就行。
    return {
      at: now + minWaitSeconds * 1000,
      source: 'quota-available',
      exceedsMaxWait: false,
      waitMs: minWaitSeconds * 1000,
      reason: 'rate-limit',
    };
  } else if (probeResetAt) {
    base = parseTimestamp(probeResetAt);
    source = 'quota-probe';
  } else if (resetHint?.at) {
    base = parseTimestamp(resetHint.at);
    source = resetHint.source || 'error-hint';
  } else if (lastSuccessAt) {
    base = lastSuccessAt + windowMs;
    source = 'rolling-window';
    // 最近一次成功已经隔了超过一个整窗 → 那时候算出来的窗口本来就偏晚，
    // 不再补缓冲，免得越等越久。
    needBuffer = lastSuccessAt <= now - windowMs;
  } else {
    base = now + windowMs;
    source = 'now+window';
    needBuffer = true;
  }
  if (!base) {
    base = now + windowMs;
    source = 'now+window';
    needBuffer = true;
  }

  let at = base + (needBuffer ? bufferMs : 0);

  // 已经过期（比如 retry-after 给的是过去时间）→ 至少等一小会儿再试。
  const floor = now + minWaitSeconds * 1000;
  if (at < floor) at = floor;

  const waitMs = at - now;
  return {
    at,
    source,
    exceedsMaxWait: waitMs > maxWaitMs,
    waitMs,
    reason: 'quota-exhausted',
  };
}

/** 把毫秒说成人话。 */
export function formatDuration(ms) {
  if (ms <= 0) return '0 秒';
  const s = Math.round(ms / 1000);
  const d = Math.floor(s / 86400);
  const h = Math.floor((s % 86400) / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = s % 60;
  const parts = [];
  if (d) parts.push(`${d} 天`);
  if (h) parts.push(`${h} 小时`);
  if (m) parts.push(`${m} 分`);
  if (sec && !d && !h) parts.push(`${sec} 秒`);
  return parts.join(' ') || '0 秒';
}

/**
 * 可被 Ctrl+C 打断的 sleep。
 * 等待几小时是常态，用户必须能随时中止——用不可中断的 setTimeout 就做不到。
 */
export function sleep(ms, { signal, onTick } = {}) {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(new Error('aborted'));
      return;
    }
    const step = 1000;
    let waited = 0;
    const timer = setInterval(() => {
      waited += step;
      onTick?.(waited, ms);
      if (waited >= ms) {
        clearInterval(timer);
        signal?.removeEventListener?.('abort', onAbort);
        resolve();
      }
    }, step);
    function onAbort() {
      clearInterval(timer);
      reject(new Error('aborted'));
    }
    signal?.addEventListener?.('abort', onAbort, { once: true });
  });
}
