import { test } from 'node:test';
import assert from 'node:assert/strict';
import { join } from 'node:path';
import { resolveExecutable, findRetiredShim, fallbackDirs, searchDirs } from '../src/which.mjs';
import { runAgentOnce } from '../src/runner.mjs';
import { mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';

test('能在 PATH 里解析出可执行文件的完整路径', () => {
  const p = resolveExecutable('node');
  assert.ok(p, '应该能解析出 node');
  assert.ok(p.includes('node'));
});

test('解析不存在的可执行文件返回 null', () => {
  assert.equal(resolveExecutable('definitely-not-a-real-binary-xyz-123'), null);
});

test('给了绝对路径且文件存在时直接返回', () => {
  const p = resolveExecutable(process.execPath);
  assert.equal(p, process.execPath);
});

test('给了绝对路径但文件不存在时返回 null', () => {
  assert.equal(resolveExecutable(join(process.cwd(), 'definitely-not-here.exe')), null);
});

test('回归测试：Windows 上 spawn .cmd shim 不会 ENOENT', async (t) => {
  // npm 全局装的 CLI 是 .cmd shim，CreateProcess 不做 PATHEXT 解析，
  // 直接 spawn('claude') 会 ENOENT。resolveExecutable 负责补上这一步。
  const resolved = resolveExecutable('claude');
  if (!resolved) {
    t.skip('本机没装 claude（或 node 版本切换后被 nvm 退役），跳过');
    return;
  }
  const res = await runAgentOnce({
    bin: 'claude',
    args: ['--version'],
    cwd: process.cwd(),
  });
  assert.equal(res.spawnError, undefined, `不应启动失败: ${res.spawnError}`);
  assert.equal(res.code, 0, `--version 应正常退出，实际 ${res.code}\n${res.stderr}`);
});

test('能发现 nvm 退役的 shim', () => {
  const dir = mkdtempSync(join(tmpdir(), 'mmr-retired-'));
  writeFileSync(join(dir, 'claude.exe.nvm-retired-46c70a84d784'), '');
  const found = findRetiredShim('claude', process.env, [dir]);
  assert.ok(found);
  assert.match(found, /claude\.exe\.nvm-retired-/);
});

test('搜索目录里包含 PATH 之外的兜底位置', () => {
  const dirs = searchDirs();
  const fb = fallbackDirs();
  for (const d of fb) assert.ok(dirs.includes(d), `兜底目录 ${d} 应在搜索列表里`);
});
