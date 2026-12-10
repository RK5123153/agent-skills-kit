/**
 * Agent CLI 适配器。
 *
 * 每个适配器只需要回答一个问题：怎么用「同一个会话」把 agent 再叫起来。
 * 之所以做成插件式，是因为不同 CLI 的续跑参数完全不同，
 * 而各家额度策略又都不一样——把这两件事解耦，加一个新 CLI 只需加一个适配器。
 */
import { readdirSync, statSync, existsSync, openSync, readSync, closeSync } from 'node:fs';
import { homedir } from 'node:os';
import { join, dirname, resolve } from 'node:path';
import { discoverClaude } from './discover.mjs';

/**
 * Claude Code（用 ANTHROPIC_BASE_URL 指向 MiniMax / 其他兼容网关时也适用）。
 * -p 是 headless 模式；--resume <sessionId> 恢复指定会话；--continue 恢复最近一次。
 * 这两个组合已在本机实测通过。
 */
const claude = {
  id: 'claude',
  name: 'Claude Code',
  bin: 'claude',
  supportsHeadless: true,
  buildArgs({ sessionId, prompt, extra = [] }) {
    const resume = sessionId ? ['--resume', sessionId] : ['--continue'];
    return ['-p', ...resume, prompt, ...extra];
  },
};

/**
 * MiniMax 自家的 Code CLI。
 * 参数名按社区资料写成 --continue / --resume <id>，未经官方文档核实，
 * 因此完全可以在配置里用 agentArgs 模板覆盖。
 */
const mcode = {
  id: 'mcode',
  name: 'MiniMax Code',
  bin: 'mcode',
  supportsHeadless: false,
  buildArgs({ sessionId, prompt, extra = [] }) {
    const resume = sessionId ? ['--resume', sessionId] : ['--continue'];
    return [...resume, prompt, ...extra];
  },
};

export const AGENTS = { claude, mcode };

export function getAgent(config) {
  if (config.agentArgs) {
    // 语义约定：agentBin = 可执行文件，agentArgs = 传给它的参数（不含可执行文件）。
    // 这样模板里不用重复写可执行文件，也不会出现 node node ... 这种重复。
    if (!config.agentBin) {
      throw new Error('配置了 agentArgs 就必须同时配置 agentBin（可执行文件路径）。');
    }
    return {
      id: 'custom',
      name: '自定义',
      bin: config.agentBin,
      supportsHeadless: true,
      buildArgs({ sessionId, prompt, extra = [] }) {
        const tpl = Array.isArray(config.agentArgs) ? config.agentArgs : String(config.agentArgs).split(' ');
        const filled = tpl.map((a) =>
          a
            .replaceAll('{sessionId}', sessionId || '')
            .replaceAll('{prompt}', prompt)
        );
        return filled.filter((a) => a !== '').concat(extra);
      },
    };
  }
  const a = AGENTS[config.agent];
  if (!a) {
    throw new Error(
      `未知的 agent: ${config.agent}。可选: ${Object.keys(AGENTS).join(', ')}，或用 agentArgs 自定义。`
    );
  }
  // 没显式配 agentBin 时自动发现 Claude 的安装位置——每个人的装法都不一样，
  // 硬编码路径不可移植。发现不到就退回命令名，让后面的报错更具体。
  let bin = config.agentBin || a.bin;
  let binSource = config.agentBin ? '配置项 agentBin' : '默认命令名';
  if (!config.agentBin && a.id === 'claude') {
    const found = discoverClaude();
    if (found) {
      bin = found.path;
      binSource = found.source;
    }
  }
  return { ...a, bin, binSource };
}

/**
 * 把工作目录转成 Claude Code 用来给会话分目录的编码名。
 * 规则：非字母数字一律换成 '-'（F:\a\b → F--a-b）。
 */
export function encodeProjectDir(cwd) {
  return cwd.replace(/[^a-zA-Z0-9]/g, '-');
}

export function claudeConfigDir() {
  return process.env.CLAUDE_CONFIG_DIR || join(homedir(), '.claude');
}

export function claudeProjectsDir() {
  return join(claudeConfigDir(), 'projects');
}

/**
 * 从 transcript 末尾读出这个会话的真实元信息。
 *
 * 为什么不信文件名：文件名一般是 uuid，但真实 sessionId 写在每一行 JSON 的
 * sessionId 字段里。读到它才算是「确切的会话 id」——恢复错一个字符，
 * Claude Code 就会开一个全新会话，之前攒的上下文全部白费。
 * 同时读出 cwd，能确认这个会话确实属于当前项目。
 */
export function readSessionMeta(file) {
  let fd;
  try {
    const size = statSync(file).size;
    if (!size) return null;
    fd = openSync(file, 'r');
    // 只读末尾 16KB：最后一行通常不到 1KB，够找到完整的一行。
    const len = Math.min(size, 16 * 1024);
    const buf = Buffer.alloc(len);
    readSync(fd, buf, 0, len, size - len);
    const lines = buf.toString('utf8').split('\n').filter(Boolean);
    for (let i = lines.length - 1; i >= 0; i--) {
      try {
        const o = JSON.parse(lines[i]);
        if (o && typeof o === 'object') {
          return {
            sessionId: typeof o.sessionId === 'string' ? o.sessionId : null,
            cwd: typeof o.cwd === 'string' ? o.cwd : null,
            timestamp: typeof o.timestamp === 'string' ? o.timestamp : null,
          };
        }
      } catch {
        // 末尾那行可能被截断了，继续往前找。
      }
    }
  } catch {
    /* 文件可能刚被清理或没有权限 */
  } finally {
    try {
      if (fd !== undefined) closeSync(fd);
    } catch {
      /* ignore */
    }
  }
  return null;
}

/**
 * 找出某个工作目录下最近的一个会话 id。
 *
 * 为什么要一层层往上找：Claude Code 按 cwd 编码分目录，从子目录跑 mmr 时
 * 精确目录是空的。这时候退到「全局最近一个」很可能恢复的是**别的项目**的会话——
 * 上下文完全对不上，等几小时醒来跑的是错的活。所以先把祖先目录翻一遍，
 * 实在找不到才考虑全局（并且要显式点头才用）。
 *
 * 排序用 transcript 里最后一条消息的时间戳，而不是文件 mtime：
 * mtime 会被复制、备份、同步工具改写，时间戳不会。
 */
export function findLatestSessionId(cwd, { projectsDir = claudeProjectsDir() } = {}) {
  if (!existsSync(projectsDir)) return { sessionId: null, reason: `目录不存在: ${projectsDir}` };

  const candidates = [];
  const pushFrom = (dir, scope, scopeDir) => {
    if (!existsSync(dir)) return;
    let names;
    try {
      names = readdirSync(dir);
    } catch {
      return;
    }
    for (const f of names) {
      if (!f.endsWith('.jsonl')) continue;
      const full = join(dir, f);
      try {
        const st = statSync(full);
        if (!st.isFile() || !st.size) continue; // 空会话不算
        const meta = readSessionMeta(full);
        const ts = meta?.timestamp ? Date.parse(meta.timestamp) : NaN;
        candidates.push({
          sessionId: meta?.sessionId || f.replace(/\.jsonl$/, ''),
          cwd: meta?.cwd || null,
          mtime: st.mtimeMs,
          timestamp: Number.isFinite(ts) ? ts : st.mtimeMs,
          path: full,
          scope,
          scopeDir,
        });
      } catch {
        /* 文件可能刚被清理，忽略 */
      }
    }
  };

  // 先当前目录，再逐级祖先目录。
  const chain = [];
  let cur = resolve(cwd);
  for (;;) {
    chain.push(cur);
    const parent = dirname(cur);
    if (!parent || parent === cur) break;
    cur = parent;
  }
  chain.forEach((dir, i) => {
    pushFrom(join(projectsDir, encodeProjectDir(dir)), i === 0 ? 'exact' : 'ancestor', dir);
  });

  if (candidates.length === 0) {
    let dirs;
    try {
      dirs = readdirSync(projectsDir);
    } catch {
      return { sessionId: null, reason: '会话目录读不出来' };
    }
    for (const d of dirs) {
      const full = join(projectsDir, d);
      try {
        if (statSync(full).isDirectory()) pushFrom(full, 'global', d);
      } catch {
        /* ignore */
      }
    }
  }
  if (candidates.length === 0) return { sessionId: null, reason: '没有找到任何会话记录' };

  candidates.sort((a, b) => b.timestamp - a.timestamp);
  const best = candidates[0];
  return {
    sessionId: best.sessionId,
    scope: best.scope,
    scopeDir: best.scopeDir,
    path: best.path,
    cwd: best.cwd,
    timestamp: best.timestamp,
  };
}
