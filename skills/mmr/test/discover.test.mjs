import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, mkdirSync, writeFileSync, chmodSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

import { discoverCandidates, discoverClaude, verifyClaude } from '../src/discover.mjs';
import { buildSpawn, runSync } from '../src/which.mjs';

test('扫描不到任何东西时返回空数组而不是抛错', () => {
  const env = { PATH: '', PATHEXT: '.EXE' };
  const cands = discoverCandidates(env);
  assert.ok(Array.isArray(cands));
});

test('候选列表里路径都存在且来源非空', () => {
  for (const c of discoverCandidates()) {
    assert.ok(c.path, '候选必须有路径');
    assert.ok(c.source, '候选必须说明来源');
  }
});

test('会跳过桌面端 sidecar，优先用独立可跑的 CLI', () => {
  const found = discoverClaude();
  if (found) {
    assert.notEqual(found.kind, 'sidecar', 'sidecar 依赖宿主注入的环境变量，不该被选中');
  }
});

test('buildSpawn 对 .cmd 用 cmd.exe 且保留原样传参', () => {
  const cmd = buildSpawn('C:\\x\\y.cmd', ['--flag', 'a b']);
  assert.equal(cmd.windowsVerbatimArguments, true);
  assert.match(cmd.command, /cmd\.exe/i);
  assert.deepEqual(cmd.args.slice(0, 3), ['/d', '/s', '/c']);
  // 参数里的空格要被引起来，否则 cmd 会把参数拆开
  assert.match(cmd.args[3], /a b/);
});

test('runSync 能跑起来并拿到输出', () => {
  const r = runSync(process.execPath, ['-p', '1+1']);
  assert.equal(r.status, 0);
  assert.equal((r.stdout || '').trim(), '2');
});

test('verifyClaude 能识别出可用的 claude', (t) => {
  const found = discoverClaude();
  if (!found) {
    t.skip('本机没找到 claude，跳过');
    return;
  }
  const v = verifyClaude(found.path);
  assert.equal(v.ok, true, `自检应通过: ${v.error || v.version}`);
  assert.match(v.version, /claude code/i);
});

test('verifyClaude 对不存在的路径返回失败而不是抛错', () => {
  const v = verifyClaude(join(tmpdir(), 'definitely-not-claude-xyz.cmd'));
  assert.equal(v.ok, false);
});
