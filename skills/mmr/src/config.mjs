/**
 * 配置加载。
 *
 * 优先级：命令行参数 > 环境变量 > 配置文件 > 内置默认值。
 * 配置文件默认在 ~/.mmr/config.json，可用 MMR_CONFIG 覆盖路径。
 */
import { readFileSync, writeFileSync, mkdirSync, existsSync } from 'node:fs';
import { homedir } from 'node:os';
import { join, dirname } from 'node:path';

export const DEFAULTS = {
  // 用哪个 agent CLI：claude = Claude Code，mcode = MiniMax Code
  agent: 'claude',

  // 额度窗口长度（分钟）。MiniMax 编程套餐是 5 小时滚动窗口。
  windowMinutes: 300,

  // 重置后额外等的缓冲分钟数——避免卡在窗口边界上再撞一次墙。
  bufferMinutes: 5,

  // 单次等待的上限（分钟）。防止算出个离谱的时间把人卡住。
  maxWaitMinutes: 360,

  // 最多重试多少轮。
  maxRetries: 20,

  // 判定为「瞬时故障」时的退避序列（秒）。走到末尾就停在最后一个值。
  transientBackoffSeconds: [5, 15, 45, 120, 300],

  // 裸 429（错误体里没有额度关键词）连续出现多少次后，升级按额度耗尽处理。
  bare429EscalateAfter: 3,

  // 算出来的重置时刻已经过去时的最短等待秒数。
  minWaitSeconds: 30,

  // 续跑时喂给 agent 的提示词。
  // 关键：让 agent 先自述进度再动手，避免上下文有缺口时盲跑烧额度。
  prompt:
    '继续之前中断的任务。第一步先输出：当前进度、已完成与未完成清单、最后一个失败点。' +
    '确认断点后再动手，不要重做已完成的部分。',

  // 额外的「额度耗尽」正则。默认已覆盖中英文常见表述，这里是留给特殊定制的。
  extraQuotaPatterns: [],

  // 可插拔的额度查询器：命令模板或 URL。
  // 配了它就优先用它算重置时间；不配则自动走 MiniMax 官方额度接口
  // （GET {host}/v1/token_plan/remains），再不行才退回本地滚动窗口推算。
  // 形态一：{ "type": "command", "cmd": "my-quota-cli --json" }，输出需含 resetAt 或 remainingMs
  // 形态二：{ "type": "http", "url": "https://...", "headers": {} }，响应 JSON 同上
  quotaProbe: null,

  // MiniMax 额度接口的覆盖项。
  // baseUrl 只在「Claude Code 用的兼容端点推不出主机」时才需要填，例如
  // "https://api.minimaxi.com"。apiKey 刻意不提供配置入口：密钥请走
  // MINIMAX_API_KEY 环境变量，别在 ~/.mmr/config.json 里留明文副本。
  minimax: {
    baseUrl: null,
  },

  // 等待额度重置期间，每隔多少秒回官方接口复查一次（发现额度提前放出来就立刻继续）。
  quotaPollSeconds: 120,

  // 自定义 agent 启动参数模板。{sessionId} / {prompt} 会被替换。
  // 不填就用内置适配器。
  agentArgs: null,

  // agent 可执行文件路径，默认从 PATH 找。
  agentBin: null,
};

export function defaultConfigPath() {
  return process.env.MMR_CONFIG || join(homedir(), '.mmr', 'config.json');
}

export function defaultStatePath() {
  return process.env.MMR_STATE || join(homedir(), '.mmr', 'state.json');
}

function isPlainObject(v) {
  return v !== null && typeof v === 'object' && !Array.isArray(v);
}

/** 深合并：file 覆盖 defaults，数组整体替换（用户想把退避序列改成别的就整个换掉）。 */
export function mergeConfig(defaults, file) {
  const out = { ...defaults };
  for (const [k, v] of Object.entries(file || {})) {
    if (v === undefined) continue;
    out[k] = isPlainObject(v) && isPlainObject(defaults[k]) ? mergeConfig(defaults[k], v) : v;
  }
  return out;
}

export function loadConfig(path = defaultConfigPath()) {
  if (!existsSync(path)) return { ...DEFAULTS, _path: path };
  let parsed;
  try {
    parsed = JSON.parse(readFileSync(path, 'utf8'));
  } catch (err) {
    throw new Error(`配置文件解析失败: ${path}\n${err.message}`);
  }
  return { ...mergeConfig(DEFAULTS, parsed), _path: path };
}

export function saveConfig(config, path = defaultConfigPath()) {
  const clone = { ...config };
  delete clone._path;
  mkdirSync(dirname(path), { recursive: true });
  writeFileSync(path, JSON.stringify(clone, null, 2) + '\n', 'utf8');
  return path;
}
