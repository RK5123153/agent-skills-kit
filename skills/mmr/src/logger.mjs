/**
 * 日志工具。
 *
 * 刻意全部写到 stderr：agent CLI 的 stdout 是用户的正事（回答、diff、进度），
 * 我们的状态行混进去会污染管道和 Ctrl+C 时的回看体验。
 */
import { appendFileSync } from 'node:fs';

const LEVELS = { debug: 10, info: 20, warn: 30, error: 40 };

let currentLevel = LEVELS.info;
let logFile = null;

export function setLevel(name) {
  if (LEVELS[name]) currentLevel = LEVELS[name];
}

export function setLogFile(path) {
  logFile = path;
}

function stamp() {
  return new Date().toISOString().replace('T', ' ').slice(0, 19);
}

function emit(level, color, tag, args) {
  if (LEVELS[level] < currentLevel) return;
  const text = args
    .map((a) => (typeof a === 'string' ? a : safeStringify(a)))
    .join(' ');
  const line = `${stamp()} [${tag}] ${text}`;
  process.stderr.write(`${color}${line}\x1b[0m\n`);
  if (logFile) {
    try {
      appendFileSync(logFile, `${stamp()} [${tag}] ${text}\n`);
    } catch {
      /* 日志文件写失败不应该影响主流程 */
    }
  }
}

function safeStringify(v) {
  try {
    return JSON.stringify(v);
  } catch {
    return String(v);
  }
}

export const log = {
  debug: (...a) => emit('debug', '\x1b[90m', 'mmr', a),
  info: (...a) => emit('info', '\x1b[36m', 'mmr', a),
  warn: (...a) => emit('warn', '\x1b[33m', 'mmr', a),
  error: (...a) => emit('error', '\x1b[31m', 'mmr', a),
};
