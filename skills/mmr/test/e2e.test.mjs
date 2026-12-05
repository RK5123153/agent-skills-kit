/**
 * 端到端：跑一次真的 mmr CLI，验证
 *   agent 报额度耗尽 → mmr 判定为 quota → 等待 → 用同一个命令再跑一次 → 成功
 *
 * 用假 agent（test/fixtures/mock-agent.mjs）而不是真的 claude，
 * 这样既能验证完整链路，又不会消耗用户额度、也不会真的等 5 小时。
 */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, writeFileSync, readFileSync, existsSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { spawnSync } from 'node:child_process';

const here = dirname(fileURLToPath(import.meta.url));
const root = dirname(here);
const mmrBin = join(root, 'bin', 'mmr.mjs');
const mockAgent = join(here, 'fixtures', 'mock-agent.mjs');

test('端到端：额度耗尽后自动等待并恢复成功', () => {
  const tmp = mkdtempSync(join(tmpdir(), 'mmr-e2e-'));
  const counter = join(tmp, 'counter.txt');
  const configPath = join(tmp, 'config.json');
  const statePath = join(tmp, 'state.json');

  writeFileSync(
    configPath,
    JSON.stringify({
      agent: 'claude',
      agentBin: process.execPath,
      agentArgs: [mockAgent, counter, '1'],
      windowMinutes: 0.05, // 3 秒，模拟「窗口很短」的测试场景
      bufferMinutes: 0,
      maxWaitMinutes: 1,
      minWaitSeconds: 0.5,
      maxRetries: 5,
      transientBackoffSeconds: [1],
    })
  );

  const started = Date.now();
  const res = spawnSync(process.execPath, [mmrBin, 'resume', '--cwd', tmp, '--session', 'e2e-fixed-session'], {
    env: {
      ...process.env,
      MMR_CONFIG: configPath,
      MMR_STATE: statePath,
    },
    encoding: 'utf8',
    timeout: 60000,
  });
  const elapsed = Date.now() - started;

  const out = `${res.stdout || ''}${res.stderr || ''}`;
  assert.equal(res.status, 0, `退出码应为 0，实际 ${res.status}\n${out}`);

  // 假 agent 被调了两次：第一次报额度耗尽，第二次成功
  assert.equal(readFileSync(counter, 'utf8').trim(), '2');

  // 输出里应能看到「额度耗尽」的判定与等待
  assert.match(out, /额度耗尽/);
  assert.match(out, /AGENT_OK round=2/);

  // 确实等过了（>= 1.5 秒），而不是立刻重试
  assert.ok(elapsed >= 1500, `应至少等待 1.5 秒，实际 ${elapsed}ms`);

  // 状态文件记下了成功时刻
  assert.ok(existsSync(statePath));
  const state = JSON.parse(readFileSync(statePath, 'utf8'));
  assert.ok(state.lastSuccessAt > 0);
  assert.equal(state.totalRuns, 1);
});

test('端到端：--once 模式不重试，直接返回失败', () => {
  const tmp = mkdtempSync(join(tmpdir(), 'mmr-e2e-'));
  const counter = join(tmp, 'counter.txt');
  const configPath = join(tmp, 'config.json');
  const statePath = join(tmp, 'state.json');

  writeFileSync(
    configPath,
    JSON.stringify({
      agentBin: process.execPath,
      agentArgs: [mockAgent, counter, '5'],
      windowMinutes: 0.05,
      bufferMinutes: 0,
      maxWaitMinutes: 1,
      minWaitSeconds: 0.5,
    })
  );

  const res = spawnSync(process.execPath, [mmrBin, 'resume', '--cwd', tmp, '--once', '--session', 'e2e-fixed-session'], {
    env: { ...process.env, MMR_CONFIG: configPath, MMR_STATE: statePath },
    encoding: 'utf8',
    timeout: 30000,
  });

  assert.notEqual(res.status, 0, '一次性模式失败应返回非 0');
  assert.equal(readFileSync(counter, 'utf8').trim(), '1', '不应重试');
});
