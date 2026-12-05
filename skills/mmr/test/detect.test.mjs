import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  classify,
  extractErrorInfo,
  extractResetHint,
  parseTimestamp,
} from '../src/detect.mjs';

test('额度耗尽：英文 insufficient balance', () => {
  const r = classify({ exitCode: 1, stderr: 'API Error: 429 insufficient balance' });
  assert.equal(r.kind, 'quota');
});

test('额度耗尽：中文 额度不足', () => {
  const r = classify({ exitCode: 1, stderr: '当前套餐额度不足，请稍后再试' });
  assert.equal(r.kind, 'quota');
});

test('额度耗尽：JSON 错误体里的 type', () => {
  const body = JSON.stringify({
    type: 'error',
    error: { type: 'rate_limit_error', message: 'usage limit reached' },
  });
  const r = classify({ exitCode: 1, stderr: body });
  assert.equal(r.kind, 'quota');
});

test('瞬时故障：too many requests 不算额度耗尽', () => {
  const r = classify({ exitCode: 1, stderr: 'Error: too many requests' });
  assert.equal(r.kind, 'transient');
});

test('瞬时故障：网络错误', () => {
  const r = classify({ exitCode: 1, stderr: 'fetch failed: ECONNRESET' });
  assert.equal(r.kind, 'transient');
});

test('裸 429 单独归类，交给 runner 决定是否升级', () => {
  const r = classify({ exitCode: 429, stderr: '' });
  assert.equal(r.kind, 'bare429');
});

test('无法识别的失败归为 unknown', () => {
  const r = classify({ exitCode: 1, stderr: 'something entirely different' });
  assert.equal(r.kind, 'unknown');
});

test('疑似额度：无可用渠道归为 suspect', () => {
  const r = classify({ exitCode: 1, stderr: '当前分组下无可用渠道' });
  assert.equal(r.kind, 'suspect');
});

test('用户自定义模式可以扩充额度识别', () => {
  const r = classify(
    { exitCode: 1, stderr: 'ERR_QUOTA_BALANCE_ZERO' },
    [/ERR_QUOTA_BALANCE_ZERO/]
  );
  assert.equal(r.kind, 'quota');
});

test('extractErrorInfo 能从混杂输出里抠出 JSON 错误体', () => {
  const text = 'some log line\n{"error":{"type":"rate_limit_error","message":"boom","code":2013}}\nmore';
  const info = extractErrorInfo(text);
  assert.equal(info.type, 'rate_limit_error');
  assert.equal(info.message, 'boom');
  assert.equal(info.code, 2013);
});

test('extractResetHint 能读出 retry-after 秒数', () => {
  const hint = extractResetHint('retry after 120 seconds');
  assert.ok(hint);
  assert.equal(hint.source, 'retry-after');
  assert.ok(hint.at > Date.now());
});

test('extractResetHint 能读出 reset_at 绝对时间戳', () => {
  const ts = Math.floor(Date.now() / 1000) + 600;
  const hint = extractResetHint(`{"reset_at":${ts}}`);
  assert.ok(hint);
  assert.equal(hint.source, 'error.reset_at');
});

test('parseTimestamp 同时支持秒和毫秒', () => {
  assert.equal(parseTimestamp(1700000000), 1700000000000);
  assert.equal(parseTimestamp(1700000000000), 1700000000000);
  assert.equal(parseTimestamp('2026-12-05T10:00:00Z'), Date.parse('2026-12-05T10:00:00Z'));
});
