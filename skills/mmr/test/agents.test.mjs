import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, mkdirSync, writeFileSync, utimesSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

import { getAgent, encodeProjectDir, findLatestSessionId } from '../src/agents.mjs';

test('工作目录编码规则：非字母数字换成 -', () => {
  assert.equal(encodeProjectDir('F:\\SystemFiles\\Desktop\\claudeAIGC\\smartqa-service'),
    'F--SystemFiles-Desktop-claudeAIGC-smartqa-service');
});

test('claude 适配器：有会话 id 时用 --resume', () => {
  const a = getAgent({ agent: 'claude' });
  const args = a.buildArgs({ sessionId: 'abc-123', prompt: '继续' });
  assert.deepEqual(args, ['-p', '--resume', 'abc-123', '继续']);
});

test('claude 适配器：没有会话 id 时用 --continue', () => {
  const a = getAgent({ agent: 'claude' });
  const args = a.buildArgs({ sessionId: null, prompt: '继续' });
  assert.deepEqual(args, ['-p', '--continue', '继续']);
});

test('mcode 适配器：按社区资料使用 --continue / --resume', () => {
  const a = getAgent({ agent: 'mcode' });
  assert.deepEqual(a.buildArgs({ sessionId: 'x1', prompt: 'p' }), ['--resume', 'x1', 'p']);
  assert.deepEqual(a.buildArgs({ sessionId: null, prompt: 'p' }), ['--continue', 'p']);
});

test('自定义 agentArgs 模板会替换 {sessionId} 和 {prompt}', () => {
  const a = getAgent({
    agentArgs: ['--resume', '{sessionId}', '{prompt}'],
    agentBin: 'my-agent',
  });
  assert.deepEqual(a.buildArgs({ sessionId: 's1', prompt: '做点事' }),
    ['--resume', 's1', '做点事']);
});

test('自定义模式必须同时给出 agentBin', () => {
  assert.throws(() => getAgent({ agentArgs: ['--x'] }), /agentBin/);
});

test('未知 agent 报出可选项', () => {
  assert.throws(() => getAgent({ agent: 'nope' }), /claude/);
});

test('能定位当前目录最近的一个会话', () => {
  const root = mkdtempSync(join(tmpdir(), 'mmr-test-'));
  const cwd = 'F:\\proj\\demo';
  const dir = join(root, encodeProjectDir(cwd));
  mkdirSync(dir, { recursive: true });

  const older = join(dir, 'aaaaaaaa-1111-2222-3333-444444444444.jsonl');
  const newer = join(dir, 'bbbbbbbb-1111-2222-3333-444444444444.jsonl');
  writeFileSync(older, '{}');
  writeFileSync(newer, '{}');
  const old = new Date(Date.now() - 60000);
  const now = new Date();
  utimesSync(older, old, old);
  utimesSync(newer, now, now);

  const found = findLatestSessionId(cwd, { projectsDir: root });
  assert.equal(found.sessionId, 'bbbbbbbb-1111-2222-3333-444444444444');
  assert.equal(found.scope, 'exact');
});

test('本目录没有会话时退回全局最近的一个', () => {
  const root = mkdtempSync(join(tmpdir(), 'mmr-test-'));
  const dir = join(root, 'other-project');
  mkdirSync(dir, { recursive: true });
  writeFileSync(join(dir, 'cccccccc-1111-2222-3333-444444444444.jsonl'), '{}');

  const found = findLatestSessionId('F:\\no\\such\\dir', { projectsDir: root });
  assert.equal(found.sessionId, 'cccccccc-1111-2222-3333-444444444444');
  assert.equal(found.scope, 'global');
});

test('从上级目录里能找到会话，而不是直接退到全局', () => {
  const root = mkdtempSync(join(tmpdir(), 'mmr-test-'));
  const parent = 'F:\\proj';
  const dir = join(root, encodeProjectDir(parent));
  mkdirSync(dir, { recursive: true });
  writeFileSync(join(dir, 'dddddddd-1111-2222-3333-444444444444.jsonl'), '{}');

  // 子目录自己没有会话，但父目录有 → 应该命中 ancestor，而不是 global。
  const found = findLatestSessionId('F:\\proj\\sub\\deep', { projectsDir: root });
  assert.equal(found.sessionId, 'dddddddd-1111-2222-3333-444444444444');
  assert.equal(found.scope, 'ancestor');
});

test('会话 id 取自 transcript 里的真实 sessionId，不是文件名', () => {
  const root = mkdtempSync(join(tmpdir(), 'mmr-test-'));
  const cwd = 'F:\\proj\\real-id';
  const dir = join(root, encodeProjectDir(cwd));
  mkdirSync(dir, { recursive: true });
  const file = join(dir, 'file-name-differs.jsonl');
  writeFileSync(
    file,
    JSON.stringify({ sessionId: 'the-real-session-id', cwd, timestamp: new Date().toISOString() }) + '\n'
  );

  const found = findLatestSessionId(cwd, { projectsDir: root });
  assert.equal(found.sessionId, 'the-real-session-id');
  assert.equal(found.cwd, cwd);
});

test('按 transcript 最后一条消息的时间排序，而不是文件 mtime', () => {
  const root = mkdtempSync(join(tmpdir(), 'mmr-test-'));
  const cwd = 'F:\\proj\\order';
  const dir = join(root, encodeProjectDir(cwd));
  mkdirSync(dir, { recursive: true });

  const write = (name, ts) =>
    writeFileSync(
      join(dir, name),
      JSON.stringify({ sessionId: name.replace('.jsonl', ''), cwd, timestamp: ts }) + '\n'
    );

  // 文件名看起来「更晚」，但 transcript 里的时间更早——mtime 会被备份/同步改写，时间戳不会。
  write('aaa.jsonl', new Date(Date.now() - 60000).toISOString());
  write('zzz.jsonl', new Date(Date.now() - 120000).toISOString());

  const found = findLatestSessionId(cwd, { projectsDir: root });
  assert.equal(found.sessionId, 'aaa');
});

test('空 transcript 不算一个会话', () => {
  const root = mkdtempSync(join(tmpdir(), 'mmr-test-'));
  const cwd = 'F:\\proj\\empty';
  const dir = join(root, encodeProjectDir(cwd));
  mkdirSync(dir, { recursive: true });
  writeFileSync(join(dir, 'empty.jsonl'), '');

  const found = findLatestSessionId(cwd, { projectsDir: root });
  assert.equal(found.sessionId, null);
});
