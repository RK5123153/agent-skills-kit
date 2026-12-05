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
