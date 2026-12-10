/**
 * MiniMax M Plan（M 套餐 / 编程套餐）额度查询。
 *
 * 官方接口（本机实测可用）：
 *   GET {api 主机}/v1/token_plan/remains
 *   Header: Authorization: Bearer <M Plan API Key>
 *
 * 返回里最关键的两个字段：
 *   end_time                      —— 当前 5 小时窗口的结束时刻（epoch ms），即额度恢复的准确时间
 *   current_interval_remaining_percent —— 当前 5 小时窗口还剩多少百分比
 *
 * 官方口径（Usage 文档）：
 *   - 5 小时窗口「从你的第一次使用开始」，窗口结束即全额恢复，下一次使用开启新窗口
 *   - 周窗口 7 天，和 5 小时窗口各自独立重置
 *   - 额度上限和请求速率上限是两回事：没到额度上限也可能被限流
 *
 * 最后一条正是本模块存在的理由。Claude Code 撞到 429 时，错误体里通常只有
 * 一句 "insufficient balance" 或 "当前分组下无可用渠道"，看不出到底是
 * 「5 小时额度用完了」（要等几小时）还是「RPM/TPM 限速」（等几十秒）。
 * 光靠看 429 猜，两种都会猜错一种——猜错的代价是让用户白等 5 小时。
 * 这个接口把两者分开：额度真的用完时 remaining_percent 会掉到 0，
 * 而单纯的限速不会动额度百分比。
 */
import { readFileSync, existsSync } from 'node:fs';
import { homedir } from 'node:os';
import { join } from 'node:path';

export const TOKEN_PLAN_PATH = '/v1/token_plan/remains';
export const RATE_LIMIT_PATH = '/v1/rate_limit';

/**
 * 兜底主机。
 * 国内版 api.minimaxi.com，国际版 api.minimax.io，两者路径一致、密钥不通用。
 */
const DEFAULT_HOSTS = ['https://api.minimaxi.com', 'https://api.minimax.io'];

/** 官方错误码里跟额度相关的几个，见 Error Codes 文档。 */
export const MINIMAX_ERRORS = {
  1002: 'rate limit（速率限制，与额度无关）',
  1008: 'insufficient balance（余额不足）',
  2049: 'invalid API Key',
  2053: 'insufficient credit（Credits 不足）',
  2056: 'usage limit exceeded（额度用尽，等下一个 5 小时窗口）',
  2057: 'not token plan token（这个 key 不是 M Plan 订阅密钥）',
  2061: 'current token plan not support model（套餐不支持该模型）',
};

function num(v) {
  if (v === null || v === undefined || v === '') return null;
  const n = Number(v);
  return Number.isFinite(n) ? n : null;
}

/** 打日志时永远不要露出完整密钥。 */
export function maskKey(key) {
  if (!key) return '(未配置)';
  const s = String(key);
  if (s.length <= 12) return `${s.slice(0, 3)}****`;
  return `${s.slice(0, 6)}…${s.slice(-4)}`;
}

/**
 * 从 Claude Code 用的兼容端点推导出额度接口主机。
 *
 *   https://api.minimaxi.com/anthropic  →  https://api.minimaxi.com
 *   https://api.minimax.io/anthropic    →  https://api.minimax.io
 *
 * 兼容端点后面挂的是 Claude Code 的 v1/messages，额度接口挂在 API 主机根上，
 * 所以要把后缀摘掉再拼 /v1/token_plan/remains。
 */
export function quotaUrlFromBase(baseUrl) {
  if (!baseUrl) return null;
  let b = String(baseUrl).trim();
  if (!/^https?:\/\//i.test(b)) return null;
  b = b.replace(/\/+$/, '');
  b = b.replace(/\/(anthropic|openai|v1|compatible-mode\/v1)$/i, '');
  return `${b}${TOKEN_PLAN_PATH}`;
}

export function rateLimitUrlFromBase(baseUrl) {
  if (!baseUrl) return null;
  let b = String(baseUrl).trim();
  if (!/^https?:\/\//i.test(b)) return null;
  b = b.replace(/\/+$/, '');
  b = b.replace(/\/(anthropic|openai|v1|compatible-mode\/v1)$/i, '');
  return `${b}${RATE_LIMIT_PATH}`;
}

/** 读 Claude Code 的 settings.json——用户的 key 通常就在这儿的 env 段里。 */
export function readClaudeSettings(env = process.env) {
  const base = env.CLAUDE_CONFIG_DIR || join(homedir(), '.claude');
  const p = join(base, 'settings.json');
  try {
    if (!existsSync(p)) return null;
    return JSON.parse(readFileSync(p, 'utf8'));
  } catch {
    return null;
  }
}

/**
 * 找到能用的 MiniMax 凭据。
 *
 * 顺序：显式配置 → 环境变量 → Claude settings.json。
 * 刻意不提供「写进 mmr 配置」的入口：密钥落到 ~/.mmr/config.json 就是多了一份
 * 明文副本，凭什么要给自己找麻烦？需要覆盖时用 MINIMAX_API_KEY 环境变量。
 */
export function resolveMiniMaxAuth(config = {}, env = process.env) {
  const mm = config.minimax || {};
  const settings = readClaudeSettings(env);
  const senv = (settings && settings.env) || {};

  let apiKey = null;
  let keySource = null;
  const take = (v, src) => {
    if (!apiKey && v) {
      apiKey = v;
      keySource = src;
    }
  };
  take(mm.apiKey, '配置项 minimax.apiKey');
  take(env.MINIMAX_API_KEY, '环境变量 MINIMAX_API_KEY');
  take(env.ANTHROPIC_AUTH_TOKEN, '环境变量 ANTHROPIC_AUTH_TOKEN');
  take(env.ANTHROPIC_API_KEY, '环境变量 ANTHROPIC_API_KEY');
  take(senv.MINIMAX_API_KEY, 'Claude settings.json env.MINIMAX_API_KEY');
  take(senv.ANTHROPIC_AUTH_TOKEN, 'Claude settings.json env.ANTHROPIC_AUTH_TOKEN');
  take(senv.ANTHROPIC_API_KEY, 'Claude settings.json env.ANTHROPIC_API_KEY');

  let baseUrl = null;
  let baseSource = null;
  if (mm.baseUrl) {
    baseUrl = mm.baseUrl;
    baseSource = '配置项 minimax.baseUrl';
  } else if (env.ANTHROPIC_BASE_URL) {
    baseUrl = env.ANTHROPIC_BASE_URL;
    baseSource = '环境变量 ANTHROPIC_BASE_URL';
  } else if (senv.ANTHROPIC_BASE_URL) {
    baseUrl = senv.ANTHROPIC_BASE_URL;
    baseSource = 'Claude settings.json env.ANTHROPIC_BASE_URL';
  }

  return { apiKey: apiKey || null, keySource, baseUrl: baseUrl || null, baseSource };
}

/**
 * 候选额度接口地址列表。
 *
 * 先用配置/环境里的主机（保证跟用户实际用的网关一致），再兜底试国内外两个官方主机。
 * 万一主机猜错，至少还有下一次机会，不会因为一次 404 就放弃探测。
 */
export function candidateQuotaUrls(baseUrl, env = process.env) {
  const urls = [];
  const push = (u) => {
    if (u && !urls.includes(u)) urls.push(u);
  };
  push(quotaUrlFromBase(baseUrl));
  for (const h of DEFAULT_HOSTS) push(`${h}${TOKEN_PLAN_PATH}`);
  // env 参数留着是为了将来按区域过滤，目前不需要。
  void env;
  return urls;
}

function parseJsonLoose(text) {
  const t = String(text).trim();
  if (!t) return null;
  try {
    return JSON.parse(t);
  } catch {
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

function normWindow(o = {}, now) {
  const startAt = num(o.startAt);
  const endAt = num(o.endAt);
  const remainingMs = num(o.remainingMs);
  const percent = num(o.percent);
  const status = num(o.status);
  // 窗口还没开过（start/end 都是 0）时，它不是「已耗尽」，而是「全新可用」。
  const started = Number.isFinite(startAt) && startAt > 0 && startAt <= now;
  const ended = !Number.isFinite(endAt) || endAt <= now;
  return {
    startAt,
    endAt,
    remainingMs,
    percent,
    status,
    totalCount: num(o.totalCount),
    usageCount: num(o.usageCount),
    started,
    ended,
  };
}

/**
 * 判定某个窗口是不是「额度已用尽」。
 *
 * 优先看 remaining_percent：它是官方给的「还剩百分之多少」，掉到 0 就是用尽。
 * 只有拿不到百分比时才退回 status==0 判定。绝不拿 total/usage 两个计数去比——
 * 实测 total 和 usage 在正常使用下都是 0，拿它们比会得出「永远没超额」的错误结论。
 */
export function isWindowExhausted(w) {
  if (!w) return false;
  if (Number.isFinite(w.percent)) return w.percent <= 0;
  if (Number.isFinite(w.status)) return w.status === 0;
  return false;
}

/**
 * 把官方返回归一化成 mmr 内部用的额度结构。
 *
 * @param {object} json  /v1/token_plan/remains 的原始 JSON
 * @param {number} now
 */
export function normalizeQuota(json, now = Date.now()) {
  const list = json?.model_remains;
  if (!Array.isArray(list) || list.length === 0) return null;
  // 目前官方只返回一个 "general" 桶。多个时取额度最紧的那个。
  const rows = list.map((r) => ({
    modelName: r?.model_name || 'general',
    interval: normWindow(
      {
        startAt: r?.start_time,
        endAt: r?.end_time,
        remainingMs: r?.remains_time,
        percent: r?.current_interval_remaining_percent,
        status: r?.current_interval_status,
        totalCount: r?.current_interval_total_count,
        usageCount: r?.current_interval_usage_count,
      },
      now
    ),
    weekly: normWindow(
      {
        startAt: r?.weekly_start_time,
        endAt: r?.weekly_end_time,
        remainingMs: r?.weekly_remains_time,
        percent: r?.current_weekly_remaining_percent,
        status: r?.current_weekly_status,
        totalCount: r?.current_weekly_total_count,
        usageCount: r?.current_weekly_usage_count,
      },
      now
    ),
  }));

  const tightest = rows.reduce((a, b) => {
    const av = a.interval.percent ?? 101;
    const bv = b.interval.percent ?? 101;
    const aw = a.weekly.percent ?? 101;
    const bw = b.weekly.percent ?? 101;
    const aScore = Math.min(av, aw);
    const bScore = Math.min(bv, bw);
    return bScore < aScore ? b : a;
  });

  const intervalExhausted = isWindowExhausted(tightest.interval);
  const weeklyExhausted = isWindowExhausted(tightest.weekly);
  let exhausted = intervalExhausted || weeklyExhausted;

  // 卡住我们的到底是哪个窗口：5 小时没恢复就等 5 小时，周窗口没恢复就等周窗口。
  // 两个都爆了要等更晚的那个（周窗口）。
  let blockedBy = null;
  let resetAt = null;
  if (weeklyExhausted) {
    blockedBy = intervalExhausted ? 'both' : 'weekly';
    resetAt = tightest.weekly.endAt;
  } else if (intervalExhausted) {
    blockedBy = 'interval';
    resetAt = tightest.interval.endAt;
  }
  // 窗口已经结束（endAt 在过去）说明额度已经放出来了，不该再等。
  if (resetAt && resetAt <= now) {
    resetAt = null;
    blockedBy = null;
    exhausted = false;
  }

  return {
    source: 'minimax-token-plan',
    modelName: tightest.modelName,
    interval: tightest.interval,
    weekly: tightest.weekly,
    intervalExhausted,
    weeklyExhausted,
    exhausted,
    blockedBy,
    resetAt,
    buckets: rows,
  };
}

/**
 * 调官方接口查额度。
 *
 * 失败不会抛异常：额度探测是锦上添花，探不到就退回本地估算，不能因此把主流程带崩。
 *
 * @returns {{ok:boolean, quota?:object, url?:string, raw?:object, error?:object}}
 */
export async function probeTokenPlan({ apiKey, urls, timeoutMs = 12000, now = Date.now() } = {}) {
  if (!apiKey || !urls?.length) return { ok: false, error: { message: '没有可用的 MiniMax 凭据' } };

  let lastError = null;
  for (const url of urls) {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), timeoutMs);
    try {
      const res = await fetch(url, {
        headers: {
          Authorization: `Bearer ${apiKey}`,
          'Content-Type': 'application/json',
        },
        signal: ctrl.signal,
      });
      const text = await res.text();
      const json = parseJsonLoose(text);

      // 这个接口 HTTP 状态码恒为 200，成败看 body 里的 base_resp.status_code。
      const status = json?.base_resp?.status_code;
      if (status === 0 || status === undefined) {
        const quota = normalizeQuota(json, now);
        if (quota) return { ok: true, quota, url, raw: json };
        lastError = { url, message: '返回里没有 model_remains' };
        continue;
      }
      const msg = json?.base_resp?.status_msg || `status_code=${status}`;
      lastError = {
        url,
        statusCode: status,
        message: msg,
        // 2057 = 这个 key 不是 M Plan 订阅密钥，换主机也没用，别再往下试了。
        fatal: status === 2057 || status === 2049,
      };
      if (lastError.fatal) break;
    } catch (err) {
      lastError = { url, message: err.message };
    } finally {
      clearTimeout(timer);
    }
  }
  return { ok: false, error: lastError };
}

/** 查 RPM/TPM 上限，doctor 里用来对照「是不是被限速了」。 */
export async function probeRateLimit({ apiKey, baseUrl, timeoutMs = 10000 } = {}) {
  const url = rateLimitUrlFromBase(baseUrl);
  if (!apiKey || !url) return { ok: false, error: { message: '没有可用的 MiniMax 凭据' } };
  try {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), timeoutMs);
    try {
      const res = await fetch(url, {
        headers: { Authorization: `Bearer ${apiKey}`, 'Content-Type': 'application/json' },
        signal: ctrl.signal,
      });
      const json = parseJsonLoose(await res.text());
      if (json?.base_resp?.status_code === 0) return { ok: true, url, raw: json };
      return { ok: false, url, error: { message: json?.base_resp?.status_msg || '未知错误' } };
    } finally {
      clearTimeout(timer);
    }
  } catch (err) {
    return { ok: false, url, error: { message: err.message } };
  }
}

/** 把额度结构渲染成人话。doctor / quota 命令用。 */
export function formatQuota(quota, { now = Date.now() } = {}) {
  const lines = [];
  const fmt = (t) => (t ? new Date(t).toLocaleString() : '—');
  const statusText = (w) => {
    if (!w) return '未知';
    if (isWindowExhausted(w)) return '已用尽';
    if (!w.started) return '尚未开始';
    return `可用（剩余 ${w.percent ?? '?'}%）`;
  };
  lines.push(`5 小时窗口 : ${fmt(quota.interval.startAt)} → ${fmt(quota.interval.endAt)}`);
  lines.push(`  状态      : ${statusText(quota.interval)}`);
  lines.push(`周窗口     : ${fmt(quota.weekly.startAt)} → ${fmt(quota.weekly.endAt)}`);
  lines.push(`  状态      : ${statusText(quota.weekly)}`);
  if (quota.exhausted && quota.resetAt) {
    lines.push(`额度恢复时间: ${fmt(quota.resetAt)}（${quota.blockedBy}）`);
  }
  lines.push(`查询时刻   : ${fmt(now)}`);
  return lines.join('\n');
}
