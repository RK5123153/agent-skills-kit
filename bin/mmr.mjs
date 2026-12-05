#!/usr/bin/env node
/**
 * mmr — Agent 额度耗尽自动续跑
 *
 * 用法速查：
 *   mmr resume            恢复当前目录最近的会话，遇额度耗尽自动等待并续跑
 *   mmr resume --session <id>
 *   mmr wrap -- <cmd...>  包裹任意命令，额度耗尽时等待后重跑同一条命令
 *   mmr doctor            环境体检
 *   mmr config show       查看配置
 */
import { parseArgs } from 'node:util';
import { existsSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import { homedir } from 'node:os';
import { join } from 'node:path';

import { loadConfig, saveConfig, defaultConfigPath, defaultStatePath } from '../src/config.mjs';
import { loadState } from '../src/state.mjs';
import { getAgent, findLatestSessionId, claudeProjectsDir } from '../src/agents.mjs';
import { runLoop } from '../src/runner.mjs';
import { classify } from '../src/detect.mjs';
import { resolveExecutable, findRetiredShim, searchDirs } from '../src/which.mjs';
import { log, setLevel } from '../src/logger.mjs';

const OPTIONS = {
  session: { type: 'string' },
  prompt: { type: 'string' },
  cwd: { type: 'string' },
  agent: { type: 'string' },
  config: { type: 'string' },
  once: { type: 'boolean', default: false },
  'dry-run': { type: 'boolean', default: false },
  'max-wait': { type: 'string' },
  verbose: { type: 'boolean', default: false },
  help: { type: 'boolean', default: false },
};

function usage() {
  process.stdout.write(`mmr — Agent 额度耗尽自动续跑

用法:
  mmr resume [选项]              恢复会话，额度耗尽时自动等待并续跑
  mmr wrap -- <命令> [选项]      包裹任意命令，额度耗尽时等待后重跑
  mmr doctor                     环境体检（依赖、配置、会话定位）
  mmr learn                      看看最近一次失败被怎么判定，并给出补充规则的建议
  mmr config show                查看当前配置
  mmr config set <键> <值>       修改配置并落盘
  mmr help

resume 选项:
  --session <id>    指定要恢复的会话 id（省略则自动取当前目录最近一个）
  --prompt <文本>   续跑时喂给 agent 的提示词
  --cwd <目录>      工作目录，默认当前目录
  --agent <名称>    claude（Claude Code）| mcode（MiniMax Code）
  --once            只跑一次，不做重试
  --dry-run         只打印将要执行的命令
  --max-wait <分钟> 单次等待上限
  --config <路径>   指定配置文件
  --verbose         打开 debug 日志

配置默认在 ${defaultConfigPath()}
`);
}

function which(bin) {
  return resolveExecutable(bin);
}

function cmdLearn(config) {
  const state = loadState();
  const tail = state.lastErrorTail;
  if (!tail) {
    process.stdout.write('还没有记录到失败输出。先跑一次 mmr resume 试试。\n');
    return;
  }
  const verdict = classify({ exitCode: 1, stdout: '', stderr: tail }, config.extraQuotaPatterns || []);
  process.stdout.write('最近一次失败输出\n');
  process.stdout.write('─────────────────────────────\n');
  process.stdout.write(tail + '\n\n');
  process.stdout.write(`当前判定: ${verdict.kind}${verdict.matched.length ? ` (${verdict.matched[0]})` : ''}\n\n`);
  if (verdict.kind === 'unknown' || verdict.kind === 'transient' || verdict.kind === 'bare429') {
    process.stdout.write('如果这段确实代表「额度耗尽」，把它加成识别规则：\n\n');
    process.stdout.write('  mmr config set extraQuotaPatterns \'["/你的关键词/"]\'\n\n');
    process.stdout.write('（值要是合法 JSON 数组；改完直接再跑 mmr resume 即可生效）\n');
  } else {
    process.stdout.write('这段已经被正确识别，无需补充规则。\n');
  }
}

async function cmdDoctor(config) {
  const agent = getAgent(config);
  process.stdout.write('mmr 体检\n');
  process.stdout.write('─────────────────────────────\n');
  process.stdout.write(`配置来源      : ${config._path}\n`);
  process.stdout.write(`状态文件      : ${defaultStatePath()}\n`);
  process.stdout.write(`agent         : ${agent.id} (${agent.name})\n`);
  const binPath = which(agent.bin);
  process.stdout.write(`agent 可执行  : ${binPath ? '✔ ' + binPath : '✘ 没找到 ' + agent.bin}\n`);
  if (!binPath) {
    const retired = findRetiredShim(agent.bin);
    if (retired) {
      process.stdout.write(`  ⚠ 找到 nvm 退役的同款 shim: ${retired}\n`);
      process.stdout.write(`    说明 node 版本切换过，${agent.bin} 没装到当前版本。\n`);
      process.stdout.write(`    修复: npm i -g @anthropic-ai/claude-code\n`);
    }
  }
  process.stdout.write(`额度窗口      : ${config.windowMinutes} 分钟（缓冲 ${config.bufferMinutes} 分钟）\n`);
  process.stdout.write(`单次等待上限  : ${config.maxWaitMinutes} 分钟\n`);
  process.stdout.write(`额度探测器    : ${config.quotaProbe ? '已配置' : '未配置（用本地滚动窗口推算）'}\n`);

  const projectsDir = claudeProjectsDir();
  process.stdout.write(`会话目录      : ${projectsDir} ${existsSync(projectsDir) ? '✔' : '✘ 不存在'}\n`);

  const cwd = process.cwd();
  const found = findLatestSessionId(cwd);
  process.stdout.write(`当前目录会话  : ${cwd}\n`);
  process.stdout.write(`  → ${found.sessionId || '未找到'} ${found.scope ? `(范围: ${found.scope})` : ''}\n`);

  const state = loadState();
  process.stdout.write(`上次成功      : ${state.lastSuccessAt ? new Date(state.lastSuccessAt).toLocaleString() : '无'}\n`);
  process.stdout.write(`累计轮次      : ${state.totalRuns} 轮，等待 ${state.totalWaits} 次\n`);
  if (!binPath) {
    process.stdout.write(`\n已搜索的目录（找不到时逐个排查）:\n`);
    for (const d of searchDirs().slice(0, 12)) process.stdout.write(`  ${d}\n`);
    process.stdout.write(`  … 共 ${searchDirs().length} 个\n`);
  }
  process.stdout.write('\n提示: mmr --dry-run 可以先看看将要执行什么命令。\n');
}

function cmdConfig(args, config) {
  const [action, key, value] = args;
  if (action === 'show' || !action) {
    const clone = { ...config };
    delete clone._path;
    process.stdout.write(JSON.stringify(clone, null, 2) + '\n');
    process.stdout.write(`\n# 文件: ${config._path}\n`);
    return;
  }
  if (action === 'set') {
    if (!key) throw new Error('用法: mmr config set <键> <值>');
    const raw = value === undefined ? '' : value;
    let parsed = raw;
    if (raw === 'true' || raw === 'false') parsed = raw === 'true';
    else if (raw !== '' && !Number.isNaN(Number(raw)) && /^-?\d+(\.\d+)?$/.test(raw)) parsed = Number(raw);
    else if (raw.startsWith('{') || raw.startsWith('[')) {
      try {
        parsed = JSON.parse(raw);
      } catch {
        /* 保持字符串 */
      }
    }
    config[key] = parsed;
    const path = saveConfig(config);
    log.info(`已写入 ${path}: ${key} = ${JSON.stringify(parsed)}`);
    return;
  }
  if (action === 'init') {
    const path = saveConfig(config);
    log.info(`已生成配置: ${path}`);
    return;
  }
  throw new Error(`未知 config 子命令: ${action}`);
}

async function cmdResume(opts, config) {
  const cwd = opts.cwd ? resolve(opts.cwd) : process.cwd();
  let sessionId = opts.session || null;

  if (!sessionId) {
    const found = findLatestSessionId(cwd);
    if (found.sessionId) {
      sessionId = found.sessionId;
      log.info(`自动定位会话 ${sessionId}${found.scope === 'global' ? '（注意：未在本目录找到，用了全局最近一个）' : ''}`);
    } else {
      log.warn(`没找到可恢复的会话（${found.reason || '无记录'}），将使用 --continue 恢复最近一次`);
    }
  }

  const agent = getAgent(config);
  const state = loadState();
  const prompt = opts.prompt || config.prompt;

  log.info(`agent=${agent.id} cwd=${cwd} session=${sessionId || '(最近一次)'}`);
  const result = await runLoop({
    config,
    state,
    agent,
    sessionId,
    prompt,
    cwd,
    once: opts.once,
    dryRun: opts['dry-run'],
    signal: controller.signal,
    statePath: defaultStatePath(),
  });
  return result;
}

async function cmdWrap(opts, positionals, config) {
  if (positionals.length === 0) throw new Error('用法: mmr wrap -- <命令> [参数...]');
  const cmd = positionals[0];
  const args = positionals.slice(1);
  const bin = cmd.includes(' ') ? cmd.split(' ')[0] : cmd;
  const rest = cmd.includes(' ') ? cmd.split(' ').slice(1) : [];
  const fullArgs = [...rest, ...args];

  const agent = {
    id: 'wrap',
    name: 'wrap',
    bin: config.agentBin || bin,
    supportsHeadless: true,
    buildArgs: () => fullArgs,
  };
  const state = loadState();
  log.info(`包裹命令: ${agent.bin} ${fullArgs.join(' ')}`);
  return runLoop({
    config,
    state,
    agent,
    sessionId: null,
    prompt: '',
    cwd: opts.cwd ? resolve(opts.cwd) : process.cwd(),
    once: opts.once,
    dryRun: opts['dry-run'],
    signal: controller.signal,
    statePath: defaultStatePath(),
  });
}

function resolve(p) {
  return p.startsWith('/') || /^[A-Za-z]:/.test(p) ? p : join(process.cwd(), p);
}

const controller = new AbortController();
process.on('SIGINT', () => {
  log.warn('收到 Ctrl+C，正在中止…');
  controller.abort();
  setTimeout(() => process.exit(130), 5000).unref?.();
});

async function main() {
  let parsed;
  try {
    parsed = parseArgs({ args: process.argv.slice(2), options: OPTIONS, allowPositionals: true, strict: true });
  } catch (err) {
    process.stderr.write(`${err.message}\n\n`);
    usage();
    process.exit(2);
    return;
  }
  const { values: opts, positionals } = parsed;
  if (opts.verbose) setLevel('debug');

  const command = positionals[0] || 'resume';
  const rest = positionals.slice(1);

  if (opts.help || command === 'help') {
    usage();
    return;
  }

  const config = loadConfig(opts.config || defaultConfigPath());
  if (opts.agent) config.agent = opts.agent;
  if (opts['max-wait']) config.maxWaitMinutes = Number(opts['max-wait']);

  try {
    switch (command) {
      case 'doctor':
        await cmdDoctor(config);
        break;
      case 'learn':
        cmdLearn(config);
        break;
      case 'config':
        cmdConfig(rest, config);
        break;
      case 'resume': {
        const result = await cmdResume(opts, config);
        // 退出码要能反映真实结果，否则脚本化调用会误以为成功了。
        if (result && result.status !== 'done' && result.status !== 'dry-run') {
          process.exitCode = result.status === 'aborted' ? 130 : 1;
        }
        break;
      }
      case 'wrap': {
        const result = await cmdWrap(opts, rest, config);
        if (result && result.status !== 'done' && result.status !== 'dry-run') {
          process.exitCode = result.status === 'aborted' ? 130 : 1;
        }
        break;
      }
      default:
        process.stderr.write(`未知命令: ${command}\n\n`);
        usage();
        process.exit(2);
    }
  } catch (err) {
    log.error(err.message);
    process.exit(1);
  }
}

main();
