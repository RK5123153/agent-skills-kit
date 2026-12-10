import { test } from 'node:test';
import assert from 'node:assert/strict';
import { computeResetAt, formatDuration } from '../src/reset.mjs';

const NOW = 1_700_000_000_000;

test('quotaProbe 给出的重置时刻优先级最高', () => {
  const probeAt = NOW + 10 * 60 * 1000;
  const r = computeResetAt({
    now: NOW,
    windowMinutes: 300,
    bufferMinutes: 0,
    maxWaitMinutes: 360,
    lastSuccessAt: NOW,
    resetHint: { at: NOW + 5 * 60 * 1000 },
    probeResetAt: probeAt,
  });
  assert.equal(r.source, 'quota-probe');
  assert.equal(r.at, probeAt);
});

test('错误体里的重置提示优先于滚动窗口推算', () => {
  const hintAt = NOW + 3 * 60 * 1000;
  const r = computeResetAt({
    now: NOW,
    windowMinutes: 300,
    bufferMinutes: 0,
    maxWaitMinutes: 360,
    lastSuccessAt: NOW,
    resetHint: { at: hintAt },
    probeResetAt: null,
  });
  assert.equal(r.source, 'error-hint');
  assert.equal(r.at, hintAt);
});

test('滚动窗口：用最近一次成功时刻 + 整窗长度', () => {
  const lastSuccessAt = NOW - 60 * 60 * 1000; // 一小时前
  const r = computeResetAt({
    now: NOW,
    windowMinutes: 300,
    bufferMinutes: 0,
    maxWaitMinutes: 360,
    lastSuccessAt,
  });
  assert.equal(r.source, 'rolling-window');
  assert.equal(r.at, lastSuccessAt + 300 * 60 * 1000);
});

test('滚动窗口不再额外加缓冲，避免等过头', () => {
  const lastSuccessAt = NOW - 60 * 60 * 1000;
  const r = computeResetAt({
    now: NOW,
    windowMinutes: 300,
    bufferMinutes: 5,
    maxWaitMinutes: 360,
    lastSuccessAt,
  });
  assert.equal(r.at, lastSuccessAt + 300 * 60 * 1000);
});

test('没有历史成功记录时退回 now + 整窗', () => {
  const r = computeResetAt({
    now: NOW,
    windowMinutes: 300,
    bufferMinutes: 5,
    maxWaitMinutes: 360,
    lastSuccessAt: null,
  });
  assert.equal(r.source, 'now+window');
  assert.equal(r.at, NOW + 305 * 60 * 1000);
});

test('算出来的时间在过去时至少等 30 秒', () => {
  const r = computeResetAt({
    now: NOW,
    windowMinutes: 300,
    bufferMinutes: 0,
    maxWaitMinutes: 360,
    lastSuccessAt: null,
    resetHint: { at: NOW - 10000 },
  });
  assert.ok(r.at >= NOW + 30000);
});

test('超过单次等待上限会被标记出来', () => {
  const r = computeResetAt({
    now: NOW,
    windowMinutes: 300,
    bufferMinutes: 0,
    maxWaitMinutes: 60,
    lastSuccessAt: null,
  });
  assert.equal(r.exceedsMaxWait, true);
});

test('MiniMax 官方给的窗口结束时刻优先于一切本地推算', () => {
  const resetAt = NOW + 137 * 60 * 1000;
  const r = computeResetAt({
    now: NOW,
    windowMinutes: 300,
    bufferMinutes: 5,
    maxWaitMinutes: 360,
    lastSuccessAt: NOW - 60 * 60 * 1000,
    resetHint: { at: NOW + 5 * 60 * 1000 },
    quota: { exhausted: true, resetAt, blockedBy: 'interval' },
  });
  assert.equal(r.source, 'minimax-5h-window');
  assert.equal(r.at, resetAt, '官方时刻是权威的，不该再叠加任何缓冲');
});

test('周窗口用尽时来源标成 weekly', () => {
  const resetAt = NOW + 3 * 24 * 60 * 60 * 1000;
  const r = computeResetAt({
    now: NOW,
    maxWaitMinutes: 360,
    quota: { exhausted: true, resetAt, blockedBy: 'weekly' },
  });
  assert.equal(r.source, 'minimax-weekly-window');
  assert.equal(r.at, resetAt);
});

test('额度其实还有 → 判定为速率限制，只等最短时间', () => {
  const r = computeResetAt({
    now: NOW,
    minWaitSeconds: 30,
    quota: { exhausted: false, resetAt: null },
  });
  assert.equal(r.source, 'quota-available');
  assert.equal(r.reason, 'rate-limit');
  assert.equal(r.waitMs, 30 * 1000);
  assert.equal(r.exceedsMaxWait, false);
});

test('额度探测不到时退回本地滚动窗口', () => {
  const r = computeResetAt({
    now: NOW,
    windowMinutes: 300,
    bufferMinutes: 0,
    lastSuccessAt: NOW - 60 * 60 * 1000,
    quota: null,
  });
  assert.equal(r.source, 'rolling-window');
});

test('formatDuration 输出可读时长', () => {
  assert.equal(formatDuration(0), '0 秒');
  assert.equal(formatDuration(45 * 1000), '45 秒');
  assert.equal(formatDuration(90 * 1000), '1 分 30 秒');
  assert.equal(formatDuration(3600 * 1000), '1 小时');
});
