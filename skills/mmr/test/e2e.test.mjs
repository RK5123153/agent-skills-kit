/**
 * 端到端：跑一次真的 mmr CLI，验证
 *   agent 报额度耗尽 → mmr 判定为 quota → 等待 → 用同一个命令再跑一次 → 成功
 *
 * 用假 agent（test/fixtures/mock-agent.mjs）而不是真的 claude，
 * 这样既能验证完整链路，又不会消耗用户额度、也不会真的等 5 小时。
 */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, writeFileSync, readFileSync, existsSync, mkdirSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { spawnSync, spawn } from 'node:child_process';

const here = dirname(fileURLToPath(import.meta.url));
const root = dirname(here);
const mmrBin = join(root, 'bin', 'mmr.mjs');
const mockAgent = join(here, 'fixtures', 'mock-agent.mjs');
const mockQuotaServer = join(here, 'fixtures', 'mock-quota-server.mjs');

/**
 * 测试必须与真实环境隔离。
 *
 * 否则测试会顺手用用户真实的 MiniMax key 去打官方接口——既慢又不稳定，
 * 更糟的是判定结果会随用户当时的额度而变。所以这里把 key 和 Claude 配置目录
 * 全部清空：跑测试不该碰用户的钱包。
 */
function hermeticEnv(tmp, extra = {}) {
  const emptyClaudeDir = join(tmp, 'no-claude');
  mkdirSync(emptyClaudeDir, { recursive: true });
  return {
    ...process.env,
    MMR_CONFIG: join(tmp, 'config.json'),
    MMR_STATE: join(tmp, 'state.json'),
    CLAUDE_CONFIG_DIR: emptyClaudeDir,
    MINIMAX_API_KEY: '',
    ANTHROPIC_AUTH_TOKEN: '',
    ANTHROPIC_API_KEY: '',
    ANTHROPIC_BASE_URL: '',
    ...extra,
  };
}

/** 起一个假的额度接口，返回它的 base URL。 */
function startQuotaServer(mode, endOffsetMs) {
  const child = spawn(process.execPath, [mockQuotaServer, mode, String(endOffsetMs)], {
    stdio: ['ignore', 'pipe', 'pipe'],
  });
  return new Promise((resolve, reject) => {
    let buf = '';
    const timer = setTimeout(() => reject(new Error('额度接口起不来')), 10000);
    child.stdout.on('data', (d) => {
      buf += d;
      const nl = buf.indexOf('\n');
      if (nl !== -1) {
        clearTimeout(timer);
        resolve({ baseUrl: buf.slice(0, nl).trim(), stop: () => child.kill() });
      }
    });
    child.on('error', reject);
  });
}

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
    env: hermeticEnv(tmp, { MMR_CONFIG: configPath, MMR_STATE: statePath }),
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
    env: hermeticEnv(tmp, { MMR_CONFIG: configPath, MMR_STATE: statePath }),
    encoding: 'utf8',
    timeout: 30000,
  });

  assert.notEqual(res.status, 0, '一次性模式失败应返回非 0');
  assert.equal(readFileSync(counter, 'utf8').trim(), '1', '不应重试');
});

test('端到端：额度窗口用尽时按官方接口给的时刻等待，而不是本地估算', async () => {
  const tmp = mkdtempSync(join(tmpdir(), 'mmr-e2e-'));
  const counter = join(tmp, 'counter.txt');
  const configPath = join(tmp, 'config.json');
  const statePath = join(tmp, 'state.json');

  // 官方接口说 2.5 秒后恢复。本地估算会按 300 分钟的窗口算（那就超时了）。
  const server = await startQuotaServer('exhausted', 2500);
  try {
    writeFileSync(
      configPath,
      JSON.stringify({
        agentBin: process.execPath,
        agentArgs: [mockAgent, counter, '1'],
        windowMinutes: 300,
        bufferMinutes: 5,
        maxWaitMinutes: 10,
        minWaitSeconds: 0.5,
        maxRetries: 5,
        quotaPollSeconds: 15,
        transientBackoffSeconds: [1],
      })
    );

    const started = Date.now();
    const res = spawnSync(process.execPath, [mmrBin, 'resume', '--cwd', tmp, '--session', 'e2e-quota'], {
      env: hermeticEnv(tmp, {
        MMR_CONFIG: configPath,
        MMR_STATE: statePath,
        MINIMAX_API_KEY: 'test-key',
        ANTHROPIC_BASE_URL: `${server.baseUrl}/anthropic`,
      }),
      encoding: 'utf8',
      timeout: 60000,
    });
    const elapsed = Date.now() - started;
    const out = `${res.stdout || ''}${res.stderr || ''}`;

    assert.equal(res.status, 0, `退出码应为 0，实际 ${res.status}\n${out}`);
    assert.equal(readFileSync(counter, 'utf8').trim(), '2', '应该等完额度后用同一会话再跑一次');
    assert.match(out, /额度耗尽/);
    assert.match(out, /官方额度接口给出的恢复时刻/);
    assert.ok(elapsed >= 2000, `应等满官方给的窗口，实际 ${elapsed}ms`);
    assert.ok(elapsed < 30000, `不该按本地 5 小时窗口等待，实际 ${elapsed}ms`);
  } finally {
    server.stop();
  }
});

test('端到端：额度其实没耗尽时按速率限制短退避，不傻等 5 小时', async () => {
  const tmp = mkdtempSync(join(tmpdir(), 'mmr-e2e-'));
  const counter = join(tmp, 'counter.txt');
  const configPath = join(tmp, 'config.json');
  const statePath = join(tmp, 'state.json');

  // 官方接口说额度还剩 97% → 这次 429 是限速，不是额度耗尽。
  const server = await startQuotaServer('available', 2500);
  try {
    writeFileSync(
      configPath,
      JSON.stringify({
        agentBin: process.execPath,
        agentArgs: [mockAgent, counter, '1'],
        windowMinutes: 300,
        bufferMinutes: 5,
        maxWaitMinutes: 1, // 一旦按本地窗口算就会超限退出
        minWaitSeconds: 0.5,
        maxRetries: 5,
        quotaPollSeconds: 15,
        transientBackoffSeconds: [1],
      })
    );

    const started = Date.now();
    const res = spawnSync(process.execPath, [mmrBin, 'resume', '--cwd', tmp, '--session', 'e2e-ratelimit'], {
      env: hermeticEnv(tmp, {
        MMR_CONFIG: configPath,
        MMR_STATE: statePath,
        MINIMAX_API_KEY: 'test-key',
        ANTHROPIC_BASE_URL: `${server.baseUrl}/anthropic`,
      }),
      encoding: 'utf8',
      timeout: 60000,
    });
    const elapsed = Date.now() - started;
    const out = `${res.stdout || ''}${res.stderr || ''}`;

    assert.equal(res.status, 0, `退出码应为 0，实际 ${res.status}\n${out}`);
    assert.equal(readFileSync(counter, 'utf8').trim(), '2');
    assert.match(out, /额度并没有用完/);
    assert.match(out, /速率限制/);
    assert.ok(elapsed < 20000, `不该长等，实际 ${elapsed}ms`);
  } finally {
    server.stop();
  }
});
