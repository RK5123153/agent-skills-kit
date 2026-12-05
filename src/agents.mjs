/**
 * Agent CLI 适配器。
 *
 * 每个适配器只需要回答一个问题：怎么用「同一个会话」把 agent 再叫起来。
 * 之所以做成插件式，是因为不同 CLI 的续跑参数完全不同，
 * 而各家额度策略又都不一样——把这两件事解耦，加一个新 CLI 只需加一个适配器。
 */
import { readdirSync, statSync, existsSync } from 'node:fs';
import { homedir } from 'node:os';
import { join } from 'node:path';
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

export function claudeProjectsDir() {
  const base = process.env.CLAUDE_CONFIG_DIR || join(homedir(), '.claude');
  return join(base, 'projects');
}

/**
 * 找出某个工作目录下最近的一个会话 id。
 *
 * 为什么要做这个：手工去翻 transcript 文件名很烦，而「刚才那个会话」几乎总是
 * 当前目录最近更新的那个。找不到精确目录时退回到全局最近的一个，并如实告知。
 */
export function findLatestSessionId(cwd, { projectsDir = claudeProjectsDir() } = {}) {
  if (!existsSync(projectsDir)) return { sessionId: null, reason: `目录不存在: ${projectsDir}` };

  const exact = join(projectsDir, encodeProjectDir(cwd));
  const candidates = [];
  const pushNewest = (dir) => {
    if (!existsSync(dir)) return;
    for (const f of readdirSync(dir)) {
      if (!f.endsWith('.jsonl')) continue;
      const full = join(dir, f);
      try {
        candidates.push({ sessionId: f.replace(/\.jsonl$/, ''), mtime: statSync(full).mtimeMs, path: full });
      } catch {
        /* 文件可能刚被清理，忽略 */
      }
    }
  };

  pushNewest(exact);
  let scope = 'exact';
  if (candidates.length === 0) {
    scope = 'global';
    for (const d of readdirSync(projectsDir)) {
      const full = join(projectsDir, d);
      try {
        if (statSync(full).isDirectory()) pushNewest(full);
      } catch {
        /* ignore */
      }
    }
  }
  if (candidates.length === 0) return { sessionId: null, reason: '没有找到任何会话记录' };

  candidates.sort((a, b) => b.mtime - a.mtime);
  return { sessionId: candidates[0].sessionId, scope, path: candidates[0].path };
}
