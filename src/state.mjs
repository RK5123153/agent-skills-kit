/**
 * 运行状态。
 *
 * 记什么：最近一次「成功」的时刻、会话 id、累计重试次数。
 * 为什么记成功时刻：滚动窗口的额度是从窗口内最早的请求开始释放的，
 * 但我们无法知道窗口里最早那次请求是什么时候。用「最近一次成功」当锚点，
 * 等满一个窗口是最保守的算法——宁可多等，绝不早醒再撞一次墙。
 */
import { readFileSync, writeFileSync, mkdirSync, existsSync } from 'node:fs';
import { dirname } from 'node:path';
import { defaultStatePath } from './config.mjs';

export function emptyState() {
  return {
    lastSuccessAt: null,
    lastFailureAt: null,
    lastErrorTail: null,
    sessionId: null,
    cwd: null,
    agent: null,
    totalRuns: 0,
    totalWaits: 0,
  };
}

export function loadState(path = defaultStatePath()) {
  if (!existsSync(path)) return { ...emptyState(), _path: path };
  try {
    return { ...emptyState(), ...JSON.parse(readFileSync(path, 'utf8')), _path: path };
  } catch {
    // 状态文件坏了不该阻断使用，重新开始计数即可。
    return { ...emptyState(), _path: path };
  }
}

export function saveState(state, path = defaultStatePath()) {
  const clone = { ...state };
  delete clone._path;
  mkdirSync(dirname(path), { recursive: true });
  writeFileSync(path, JSON.stringify(clone, null, 2) + '\n', 'utf8');
  return path;
}

export function updateState(state, patch, path = defaultStatePath()) {
  const next = { ...state, ...patch };
  saveState(next, path);
  return next;
}
