import { test } from 'node:test';
import assert from 'node:assert/strict';

import {
  quotaUrlFromBase,
  rateLimitUrlFromBase,
  normalizeQuota,
  isWindowExhausted,
  maskKey,
  candidateQuotaUrls,
  resolveMiniMaxAuth,
} from '../src/minimax.mjs';

const NOW = 1_700_000_000_000;
const HOUR = 60 * 60 * 1000;

/** 按官方 /v1/token_plan/remains 的真实形状造一条返回。 */
function tokenPlanJson(overrides = {}) {
  const row = {
    start_time: NOW - 1 * HOUR,
    end_time: NOW + 4 * HOUR,
    remains_time: 4 * HOUR,
    current_interval_total_count: 0,
    current_interval_usage_count: 0,
    model_name: 'general',
    current_weekly_total_count: 0,
    current_weekly_usage_count: 0,
    weekly_start_time: NOW - 2 * HOUR,
    weekly_end_time: NOW + 7 * 24 * HOUR - 2 * HOUR,
    weekly_remains_time: 7 * 24 * HOUR - 2 * HOUR,
    current_interval_status: 1,
    current_interval_remaining_percent: 97,
    current_weekly_status: 1,
    current_weekly_remaining_percent: 95,
    ...overrides,
  };
  return { model_remains: [row], base_resp: { status_code: 0, status_msg: 'success' } };
}

test('从兼容端点推导出额度接口地址', () => {
  assert.equal(
    quotaUrlFromBase('https://api.minimaxi.com/anthropic'),
    'https://api.minimaxi.com/v1/token_plan/remains'
  );
  assert.equal(
    quotaUrlFromBase('https://api.minimax.io/anthropic'),
    'https://api.minimax.io/v1/token_plan/remains'
  );
  assert.equal(
    quotaUrlFromBase('https://api.minimaxi.com/'),
    'https://api.minimaxi.com/v1/token_plan/remains'
  );
  assert.equal(
    rateLimitUrlFromBase('https://api.minimaxi.com/anthropic'),
    'https://api.minimaxi.com/v1/rate_limit'
  );
});

test('推不出主机时返回 null，不硬猜', () => {
  assert.equal(quotaUrlFromBase(''), null);
  assert.equal(quotaUrlFromBase(null), null);
  assert.equal(quotaUrlFromBase('not-a-url'), null);
});

test('候选地址：环境里的主机优先，官方主机兜底', () => {
  const urls = candidateQuotaUrls('https://api.minimaxi.com/anthropic');
  assert.equal(urls[0], 'https://api.minimaxi.com/v1/token_plan/remains');
  assert.ok(urls.includes('https://api.minimax.io/v1/token_plan/remains'));
  assert.equal(new Set(urls).size, urls.length, '不该有重复地址');
});

test('解析官方返回：5 小时窗口结束时刻就是额度恢复时刻', () => {
  const q = normalizeQuota(tokenPlanJson(), NOW);
  assert.equal(q.source, 'minimax-token-plan');
  assert.equal(q.interval.endAt, NOW + 4 * HOUR);
  assert.equal(q.weekly.endAt, NOW + 7 * 24 * HOUR - 2 * HOUR);
  assert.equal(q.exhausted, false);
  assert.equal(q.resetAt, null);
  assert.equal(q.interval.percent, 97);
});

test('5 小时额度用尽时给出精确的恢复时刻', () => {
  const q = normalizeQuota(
    tokenPlanJson({ current_interval_remaining_percent: 0, current_interval_status: 0 }),
    NOW
  );
  assert.equal(q.intervalExhausted, true);
  assert.equal(q.exhausted, true);
  assert.equal(q.blockedBy, 'interval');
  assert.equal(q.resetAt, NOW + 4 * HOUR);
});

test('周额度用尽时要等周窗口，不能只等 5 小时', () => {
  const q = normalizeQuota(
    tokenPlanJson({ current_weekly_remaining_percent: 0, current_weekly_status: 0 }),
    NOW
  );
  assert.equal(q.weeklyExhausted, true);
  assert.equal(q.intervalExhausted, false);
  assert.equal(q.blockedBy, 'weekly');
  assert.equal(q.resetAt, NOW + 7 * 24 * HOUR - 2 * HOUR);
});

test('两个窗口都爆了，按更晚的那个来', () => {
  const q = normalizeQuota(
    tokenPlanJson({
      current_interval_remaining_percent: 0,
      current_interval_status: 0,
      current_weekly_remaining_percent: 0,
      current_weekly_status: 0,
    }),
    NOW
  );
  assert.equal(q.blockedBy, 'both');
  assert.equal(q.resetAt, NOW + 7 * 24 * HOUR - 2 * HOUR);
});

test('窗口已经结束就算额度放出来了，不再等待', () => {
  const q = normalizeQuota(
    tokenPlanJson({
      start_time: NOW - 6 * HOUR,
      end_time: NOW - HOUR,
      remains_time: 0,
      current_interval_remaining_percent: 0,
      current_interval_status: 0,
    }),
    NOW
  );
  assert.equal(q.exhausted, false);
  assert.equal(q.resetAt, null);
});

test('拿不到百分比时才退回 status 判定', () => {
  assert.equal(isWindowExhausted({ percent: 0, status: 1 }), true);
  assert.equal(isWindowExhausted({ percent: 97, status: 0 }), false);
  assert.equal(isWindowExhausted({ percent: null, status: 0 }), true);
  assert.equal(isWindowExhausted({ percent: null, status: 1 }), false);
  assert.equal(isWindowExhausted(null), false);
});

test('计数为 0 不代表没超额——只看百分比', () => {
  // 实测 total/usage 在正常使用时都是 0，拿它们比会得出「永远没超额」的错误结论。
  const q = normalizeQuota(
    tokenPlanJson({
      current_interval_total_count: 0,
      current_interval_usage_count: 0,
      current_interval_remaining_percent: 0,
    }),
    NOW
  );
  assert.equal(q.exhausted, true);
});

test('返回里没有 model_remains 时不硬编一个额度出来', () => {
  assert.equal(normalizeQuota({ base_resp: { status_code: 0 } }, NOW), null);
  assert.equal(normalizeQuota({ model_remains: [] }, NOW), null);
  assert.equal(normalizeQuota(null, NOW), null);
});

test('密钥绝不会被完整打印出来', () => {
  const key = 'sk-cp-abcdefghijklmnopqrstuvwxyz';
  const masked = maskKey(key);
  assert.ok(!masked.includes('efghijklmnop'));
  assert.ok(masked.startsWith('sk-cp-'));
  assert.equal(maskKey(null), '(未配置)');
});

test('凭据优先取环境变量，其次 Claude settings.json', () => {
  const a = resolveMiniMaxAuth({}, { MINIMAX_API_KEY: 'k1', ANTHROPIC_AUTH_TOKEN: 'k2' });
  assert.equal(a.apiKey, 'k1');
  assert.equal(a.keySource, '环境变量 MINIMAX_API_KEY');
});
