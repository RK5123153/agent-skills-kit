/**
 * Claude Code 安装位置发现。
 *
 * 为什么需要这一层：每个人的 Claude 装得都不一样——
 *   - npm 全局装的（npm 10/11 的 .cmd / .exe launcher）
 *   - 原生安装器装的（~/.claude/local/claude）
 *   - 桌面端内置的（<APP_ROOT>/resources/app.asar.unpacked/src-tauri/binaries/claude-sidecar-*.exe）
 *   - nvm 切过 node 版本、shim 被改名成 *.nvm-retired-* 的
 * 硬编码任何路径都不可移植，所以运行时必须自己扫。
 */
import { existsSync, readdirSync, statSync } from 'node:fs';
import { join, dirname, isAbsolute, basename } from 'node:path';
import { homedir } from 'node:os';
import { resolveExecutable, searchDirs, runSync } from './which.mjs';

const isWin = process.platform === 'win32';

function pathext(env = process.env) {
  return isWin
    ? (env.PATHEXT || '.COM;.EXE;.BAT;.CMD').split(';').map((e) => e.trim()).filter(Boolean)
    : [''];
}

function existsAs(name, dir, exts) {
  for (const ext of exts) {
    const p = join(dir, name + ext);
    try {
      if (existsSync(p) && statSync(p).isFile()) return p;
    } catch {
      /* ignore */
    }
  }
  return null;
}

/** 桌面端内置的 sidecar（cc-haha 之类）。 */
function findSidecar(env = process.env) {
  const appRoot = env.CLAUDE_APP_ROOT;
  if (!appRoot) return null;
  const binDir = join(appRoot, 'resources', 'app.asar.unpacked', 'src-tauri', 'binaries');
  let entries;
  try {
    entries = readdirSync(binDir);
  } catch {
    return null;
  }
  const hit = entries.find((f) => /^claude-sidecar.*\.exe$/i.test(f));
  return hit ? join(binDir, hit) : null;
}

/** npm 全局前缀对应的 bin 目录（可能有多个：nvm 会留下旧版本目录）。 */
function npmGlobalBins(env = process.env) {
  const dirs = [];
  try {
    // 不用 shell:true —— npm 在 Windows 上是 .cmd，交给 runSync 统一处理，
    // 顺带避开 npm 11 对「带参数传 shell」的安全告警。
    const r = runSync('npm', ['prefix', '-g'], { timeout: 15000 });
    const prefix = (r.stdout || '').trim();
    if (prefix) dirs.push(prefix);
  } catch {
    /* npm 不在 PATH，忽略 */
  }
  // PATH 里那些明显是 npm 全局 bin 的目录
  for (const d of searchDirs(env)) {
    const base = basename(d);
    if (/^(nodejs|\.nodejs|node_global|npm-global|node)$/i.test(base)) dirs.push(d);
  }
  return [...new Set(dirs)];
}

/**
 * 按优先级列出所有候选的 Claude 可执行文件。
 * 顺序即优先级：显式配置 > 原生安装器 > PATH > npm 全局 bin > node 同目录 > 桌面端 sidecar
 */
export function discoverCandidates(env = process.env) {
  const out = [];
  const exts = pathext(env);

  // 1) 原生安装器（Claude Code 官方 installer 的默认位置）
  const nativeDir = join(homedir(), '.claude', 'local');
  const native = existsAs('claude', nativeDir, exts);
  if (native) out.push({ path: native, source: '原生安装器 (~/.claude/local)', kind: 'native' });

  // 2) PATH
  const inPath = resolveExecutable('claude', env);
  if (inPath) out.push({ path: inPath, source: 'PATH', kind: 'path' });

  // 3) npm 全局 bin 目录
  for (const d of npmGlobalBins(env)) {
    const p = existsAs('claude', d, exts);
    if (p) out.push({ path: p, source: `npm 全局目录 (${d})`, kind: 'npm-global' });
  }

  // 4) node 可执行文件同目录
  try {
    const nodeDir = dirname(process.execPath);
    const p = existsAs('claude', nodeDir, exts);
    if (p) out.push({ path: p, source: `node 同目录 (${nodeDir})`, kind: 'node-dir' });
  } catch {
    /* ignore */
  }

  // 5) 桌面端内置 sidecar
  const sidecar = findSidecar(env);
  if (sidecar) out.push({ path: sidecar, source: '桌面端内置 sidecar', kind: 'sidecar' });

  // 去重，保留优先级最高的
  const seen = new Set();
  return out.filter((c) => {
    const key = c.path.toLowerCase();
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}

/**
 * 找到可用的 Claude 可执行文件。
 * 跳过 sidecar：它依赖宿主注入的 CLAUDE_APP_ROOT，独立运行时未必可用。
 */
export function discoverClaude(env = process.env) {
  const cands = discoverCandidates(env);
  return cands.find((c) => c.kind !== 'sidecar') || cands[0] || null;
}

/** 检查某个路径看起来是否真是 Claude Code（跑 --version 验一下）。 */
export function verifyClaude(binPath, env = process.env) {
  try {
    // 走 runSync 是必须的：Windows 上 claude.CMD 大写扩展名不被 Node 自动改写，
    // 直接 spawn 会 EINVAL。
    const r = runSync(binPath, ['--version'], { env, timeout: 20000 });
    const out = `${r.stdout || ''}${r.stderr || ''}`.trim();
    return {
      ok: r.status === 0 && /claude code/i.test(out),
      version: out.split('\n')[0] || '',
      error: r.error ? r.error.message : '',
    };
  } catch (err) {
    return { ok: false, version: '', error: err.message };
  }
}

export { isAbsolute };
