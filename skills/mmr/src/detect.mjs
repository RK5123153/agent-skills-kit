/**
 * 错误分类：这是整个工具最核心、也最容易做错的一环。
 *
 * 要区分的是两类完全不同的失败：
 *
 *   quota    —— 额度窗口用完了。必须长等待（几小时），短退避重试只会白撞墙。
 *   transient—— 网络抖动、服务过载、临时 5xx。短退避重试就能过。
 *
 * 大量同类工具在这里偷懒：看到 429 就等 5 小时。结果一个 30 秒可恢复的抖动
 * 让用户白等 5 小时。所以这里宁可多花一点判断成本，也要把两者分开。
 */

/** 判定「额度耗尽」的文案特征（中英文都覆盖，因为不同套餐/网关文案不一致）。 */
export const QUOTA_PATTERNS = [
  /insufficient[_ ]?(balance|quota|credit|funds)/i,
  /(insufficient|exceeded|no)[_ ]?(balance|quota|credits?)\b/i,
  /usage[_ ]?limit[_ ]?(reached|exceeded)/i,
  /exceeded your (current )?(quota|usage|limit)/i,
  /quota[_ ]?(exceeded|exhausted|depleted|used up)/i,
  /(plan|coding)[_ ]?(quota|limit)[_ ]?(reached|exceeded)/i,
  /tpm[_ ]?limit|rpm[_ ]?limit/i,
  // 中文：额度/配额/余额 相关
  /(额度|配额|余额)[^\n]{0,12}(不足|耗尽|已用完|已用尽|超限|用尽|不够|超出)/,
  /(达到|超过|超出)[^\n]{0,10}(上限|限额|额度|配额)/,
  /(本月|每周|每日)[^\n]{0,8}(额度|配额)[^\n]{0,6}(已)?(用完|耗尽|超限)/,
];

/**
 * 判定「额度疑似耗尽但不完全确定」的特征。
 * 命中后先按瞬时故障短退避重试一次；连续命中两次才升级成长等待。
 */
export const SUSPECT_PATTERNS = [
  /无可用渠道/i,
  /当前分组/i,
  /overloaded\s+error/i,
  /server is busy/i,
];

/** 明确是瞬时故障的特征。 */
export const TRANSIENT_PATTERNS = [
  /ETIMEDOUT|ECONNRESET|ECONNREFUSED|EPIPE|EAI_AGAIN/i,
  /socket hang up/i,
  /fetch failed/i,
  /network error|network request failed/i,
  /too many requests/i,
  /\b50[0234]\b/,
  /service unavailable|bad gateway|gateway timeout/i,
  /connection (closed|reset|refused)/i,
  /timed? ?out/i,
  /temporarily unavailable/i,
];

function toText(stdout, stderr) {
  return [stdout, stderr].filter(Boolean).join('\n');
}

/**
 * 从输出里抠出结构化的错误信息。
 * agent CLI 一般会把 provider 返回的 JSON 错误体原样打到 stderr，
 * 里面常有 type / message / reset_at 这类字段，比正则扒文案可靠。
 */
export function extractErrorInfo(text) {
  const info = { type: null, message: null, code: null, resetAt: null, raw: null };
  if (!text) return info;

  // 逐个尝试把 { ... } 片段当 JSON 解析。日志里可能夹杂前后其它输出。
  const candidates = [];
  const braceRe = /\{[^{}]*\}/g;
  let m;
  while ((m = braceRe.exec(text)) !== null) candidates.push(m[0]);
  // 有些错误体带一层 error 嵌套，补一个宽松的匹配
  const looseRe = /\{(?:[^{}]|\{[^{}]*\})*\}/g;
  while ((m = looseRe.exec(text)) !== null) candidates.push(m[0]);

  for (const raw of candidates.reverse()) {
    let obj;
    try {
      obj = JSON.parse(raw);
    } catch {
      continue;
    }
    if (!obj || typeof obj !== 'object') continue;
    const err = obj.error && typeof obj.error === 'object' ? obj.error : obj;
    const type = err.type || obj.type || null;
    const message = err.message || obj.message || null;
    const code = err.code || obj.code || null;
    const resetAt = err.reset_at || err.resetAt || obj.reset_at || obj.resetAt || null;
    // 只要沾上任意一个有效字段就认，别把只带 reset_at 的错误体丢掉。
    if (!type && !message && !resetAt) continue;
    info.type = type;
    info.message = message;
    info.code = code;
    info.resetAt = resetAt;
    info.raw = raw;
    break;
  }
  return info;
}

/**
 * 从错误文本里找「什么时候恢复」的线索。
 * 顺序：结构化 reset_at > 文案里的 retry-after 秒数 > 文案里的绝对时间戳。
 */
export function extractResetHint(text, errorInfo = undefined) {
  // 不传 errorInfo 时自己解析一遍——调用方不该必须先 classify 才知道重置时刻。
  const info = errorInfo === undefined ? extractErrorInfo(text) : errorInfo;
  if (info?.resetAt) {
    const t = parseTimestamp(info.resetAt);
    if (t) return { at: t, source: 'error.reset_at' };
  }
  if (!text) return null;

  // retry-after: 120 / "retry after 120 seconds" / "请在 120 秒后重试"
  let m = text.match(/retry[_ -]?after["'\s:=]+(\d{1,6})/i);
  if (m) {
    const sec = Number(m[1]);
    if (Number.isFinite(sec) && sec > 0 && sec < 7 * 24 * 3600) {
      return { at: Date.now() + sec * 1000, source: 'retry-after' };
    }
  }
  m = text.match(/(?:try again in|请在)\s*(\d{1,6})\s*(seconds?|secs?|minutes?|min|秒|分钟)/i);
  if (m) {
    const n = Number(m[1]);
    const unit = /min|分钟/i.test(m[2]) ? 60 : 1;
    if (Number.isFinite(n) && n > 0) {
      return { at: Date.now() + n * unit * 1000, source: 'text-hint' };
    }
  }
  // 绝对时间戳：epoch 秒/毫秒
  m = text.match(/reset[_ -]?at["'\s:=]*(\d{10,13})/i);
  if (m) {
    const t = parseTimestamp(m[1]);
    if (t) return { at: t, source: 'text-epoch' };
  }
  // ISO 时间
  m = text.match(/reset[_ -]?at["'\s:=]*(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2})?)/i);
  if (m) {
    const t = parseTimestamp(m[1]);
    if (t) return { at: t, source: 'text-iso' };
  }
  return null;
}

export function parseTimestamp(v) {
  if (v === null || v === undefined) return null;
  if (typeof v === 'number') {
    // 10 位是秒，13 位是毫秒
    if (v > 1e12) return v;
    if (v > 1e9) return v * 1000;
    return null;
  }
  const s = String(v).trim();
  if (/^\d{10,13}$/.test(s)) return parseTimestamp(Number(s));
  const t = Date.parse(s);
  return Number.isNaN(t) ? null : t;
}

/**
 * 主判定函数。
 * @returns {{kind:'quota'|'suspect'|'transient'|'bare429'|'unknown', matched:string[], errorInfo:object}}
 */
export function classify({ exitCode = 0, stdout = '', stderr = '' } = {}, extraPatterns = []) {
  const text = toText(stdout, stderr);
  const errorInfo = extractErrorInfo(text);
  const haystack = `${text}\n${errorInfo.type || ''}\n${errorInfo.message || ''}`;

  const allQuota = [...QUOTA_PATTERNS, ...extraPatterns];
  for (const re of allQuota) {
    if (re.test(haystack)) {
      return { kind: 'quota', matched: [String(re)], errorInfo };
    }
  }
  for (const re of SUSPECT_PATTERNS) {
    if (re.test(haystack)) {
      return { kind: 'suspect', matched: [String(re)], errorInfo };
    }
  }
  for (const re of TRANSIENT_PATTERNS) {
    if (re.test(haystack)) {
      return { kind: 'transient', matched: [String(re)], errorInfo };
    }
  }
  if (exitCode === 429) {
    // 裸 429：错误体里没有额度关键词。
    // 多半是普通限流，先短退避；连续出现由 runner 升级成长等待。
    return { kind: 'bare429', matched: ['exitCode=429'], errorInfo };
  }
  return { kind: 'unknown', matched: [], errorInfo };
}

/**
 * learn 模式用：把没被任何已知模式命中的错误原样带回去，
 * 方便用户把自己的真实报错喂进 extraQuotaPatterns。
 */
export function unclassifiedTail(stdout, stderr, limit = 4000) {
  const text = toText(stdout, stderr);
  return text.length > limit ? text.slice(-limit) : text;
}
