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
import { existsSync, mkdirSync, copyFileSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import { homedir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

import { loadConfig, saveConfig, defaultConfigPath, defaultStatePath } from '../src/config.mjs';
import { loadState } from '../src/state.mjs';
import { getAgent, findLatestSessionId, claudeProjectsDir } from '../src/agents.mjs';
import { runLoop } from '../src/runner.mjs';
import { classify } from '../src/detect.mjs';
import { resolveExecutable, findRetiredShim, searchDirs } from '../src/which.mjs';
import { discoverCandidates, discoverClaude, verifyClaude } from '../src/discover.mjs';
import {
  resolveMiniMaxAuth,
  candidateQuotaUrls,
  probeTokenPlan,
  maskKey,
  formatQuota,
  isWindowExhausted,
} from '../src/minimax.mjs';
import { log, setLevel } from '../src/logger.mjs';

const OPTIONS = {
  session: { type: 'string' },
  prompt: { type: 'string' },
  cwd: { type: 'string' },
  agent: { type: 'string' },
  config: { type: 'string' },
  once: { type: 'boolean', default: false },
  'dry-run': { type: 'boolean', default: false },
  'allow-global': { type: 'boolean', default: false },
  'max-wait': { type: 'string' },
  json: { type: 'boolean', default: false },
  verbose: { type: 'boolean', default: false },
  help: { type: 'boolean', default: false },
};

function usage() {
  process.stdout.write(`mmr — Agent 额度耗尽自动续跑

用法:
  mmr resume [选项]              恢复会话，额度耗尽时自动等待并续跑
  mmr wrap -- <命令> [选项]      包裹任意命令，额度耗尽时等待后重跑
  mmr quota                      查 MiniMax 额度窗口（5 小时 / 周）
  mmr doctor                     环境体检（依赖、配置、会话定位、额度）
  mmr setup                      扫描 Claude 安装位置 → 写配置 → 安装 skill
  mmr learn                      看看最近一次失败被怎么判定，并给出补充规则的建议
  mmr config show                查看当前配置
  mmr config set <键> <值>       修改配置并落盘
  mmr help

resume 选项:
  --session <id>    指定要恢复的会话 id（省略则自动定位当前目录最近的）
  --prompt <文本>   续跑时喂给 agent 的提示词
  --cwd <目录>      工作目录，默认当前目录
  --agent <名称>    claude（Claude Code）| mcode（MiniMax Code）
  --once            只跑一次，不做重试
  --dry-run         只打印将要执行的命令
  --allow-global    允许在当前目录找不到会话时，使用全局最近的会话
  --max-wait <分钟> 单次等待上限
  --config <路径>   指定配置文件
  --verbose         打开 debug 日志

quota 选项:
  --json            输出 JSON（便于脚本处理）

配置默认在 ${defaultConfigPath()}
`);
}

function which(bin) {
  return resolveExecutable(bin);
}

function isPlainObject(v) {
  return v !== null && typeof v === 'object' && !Array.isArray(v);
}

/**
 * 一键安装：扫描 Claude 安装位置 → 写配置 → 装 skill。
 *
 * 每个人的 Claude 装法都不一样（npm 全局 / 原生安装器 / 桌面端内置），
 * 所以这里先扫，扫到哪个用哪个，并把结果固化进配置，之后就不用再猜了。
 */
function cmdSetup(config) {
  const cands = discoverCandidates();
  process.stdout.write('扫描 Claude Code 安装位置\n');
  process.stdout.write('─────────────────────────────\n');
  if (cands.length === 0) {
    process.stdout.write('✘ 没找到 Claude Code。\n');
    process.stdout.write('  装一个：npm i -g @anthropic-ai/claude-code\n');
    process.stdout.write('  或者装完后用配置项 agentBin 指定绝对路径。\n');
  } else {
    for (const c of cands) {
      process.stdout.write(`  ${c.kind === 'sidecar' ? '○' : '●'} ${c.path}\n      来源: ${c.source}\n`);
    }
  }

  const chosen = discoverClaude();
  if (chosen) {
    const v = verifyClaude(chosen.path);
    process.stdout.write(`\n选中: ${chosen.path}（${chosen.source}）\n`);
    process.stdout.write(`自检: ${v.ok ? '✔ 可用 ' + v.version : '✘ 跑不起来 ' + (v.error || v.version)}\n`);
    if (v.ok) {
      config.agentBin = chosen.path;
      const cfgPath = saveConfig(config);
      process.stdout.write(`已写入配置: ${cfgPath}\n`);
    }
  } else {
    process.stdout.write('\n未找到可用的 Claude Code，配置保持不变。\n');
  }

  // 装 skill（Claude Code 会自动发现 ~/.claude/skills 下的技能）
  const skillSrc = join(dirname(fileURLToPath(import.meta.url)), '..', 'SKILL.md');
  if (existsSync(skillSrc)) {
    const skillDir = join(homedir(), '.claude', 'skills', 'mmr');
    try {
      mkdirSync(skillDir, { recursive: true });
      copyFileSync(skillSrc, join(skillDir, 'SKILL.md'));
      process.stdout.write(`已安装 skill: ${join(skillDir, 'SKILL.md')}\n`);
      process.stdout.write('  → 之后 Claude Code 遇到额度报错会自动知道该用 mmr。\n');
    } catch (err) {
      process.stdout.write(`skill 安装失败（可手动复制）: ${err.message}\n`);
      process.stdout.write(`  源文件: ${skillSrc}\n`);
    }
  }

  process.stdout.write('\n下一步: mmr doctor 确认状态，mmr resume 开始使用。\n');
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

/**
 * 查 MiniMax 额度窗口。
 *
 * 这是 mmr 判断「到底是额度用完还是被限速」的依据，也是用户最想看到的一个数字：
 * 下一次额度到底什么时候回来。
 */
async function cmdQuota(opts, config) {
  const auth = resolveMiniMaxAuth(config);
  if (!auth.apiKey) {
    process.stderr.write('没找到 MiniMax 凭据，额度查不了。\n');
    process.stderr.write('  任选一种：\n');
    process.stderr.write('    - 设环境变量 MINIMAX_API_KEY\n');
    process.stderr.write('    - 在 Claude Code 的 settings.json 里配 env.ANTHROPIC_AUTH_TOKEN\n');
    process.stderr.write('    - 在 Claude Code 的 settings.json 里配 env.ANTHROPIC_BASE_URL（指定 API 主机）\n');
    return;
  }

  const urls = candidateQuotaUrls(auth.baseUrl);
  const result = await probeTokenPlan({ apiKey: auth.apiKey, urls });

  if (!result.ok) {
    const err = result.error || {};
    process.stderr.write(`额度查询失败: ${err.message || '未知原因'}\n`);
    if (err.url) process.stderr.write(`  接口: ${err.url}\n`);
    if (err.statusCode) {
      process.stderr.write(`  错误码: ${err.statusCode}\n`);
      const hint = { 2057: '这个 key 不是 M Plan 订阅密钥，换成套餐里的 Subscription Key。', 2049: 'API Key 无效。' };
      if (hint[err.statusCode]) process.stderr.write(`  提示: ${hint[err.statusCode]}\n`);
    }
    return;
  }

  const q = result.quota;
  if (opts.json) {
    process.stdout.write(
      JSON.stringify(
        {
          url: result.url,
          source: q.source,
          modelName: q.modelName,
          exhausted: q.exhausted,
          blockedBy: q.blockedBy,
          resetAt: q.resetAt,
          interval: q.interval,
          weekly: q.weekly,
        },
        null,
        2
      ) + '\n'
    );
    return;
  }

  process.stdout.write('MiniMax 额度\n');
  process.stdout.write('─────────────────────────────\n');
  process.stdout.write(`API Key     : ${maskKey(auth.apiKey)}  (来源: ${auth.keySource})\n`);
  process.stdout.write(`接口        : ${result.url}\n`);
  process.stdout.write(`${formatQuota(q)}\n`);
  if (q.exhausted && q.resetAt) {
    process.stdout.write(
      `\n结论: 额度已用尽（${q.blockedBy === 'weekly' || q.blockedBy === 'both' ? '周窗口' : '5 小时窗口'}），` +
        `要等到 ${new Date(q.resetAt).toLocaleString()}。\n`
    );
  } else {
    process.stdout.write('\n结论: 额度充足，可以直接跑。\n');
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
  if (agent.binSource) process.stdout.write(`发现来源      : ${agent.binSource}\n`);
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
  process.stdout.write(
    `额度探测器    : ${config.quotaProbe ? '已配置自定义 quotaProbe' : 'MiniMax 官方接口（自动）'}\n`
  );

  // 额度：能查就查，查不到就把原因说清楚，别让人猜。
  const auth = resolveMiniMaxAuth(config);
  process.stdout.write(`MiniMax 凭据  : ${auth.apiKey ? `✔ ${maskKey(auth.apiKey)}（${auth.keySource}）` : '✘ 没找到'}\n`);
  if (auth.baseUrl) process.stdout.write(`API 主机      : ${auth.baseUrl}（${auth.baseSource}）\n`);
  if (auth.apiKey) {
    const r = await probeTokenPlan({ apiKey: auth.apiKey, urls: candidateQuotaUrls(auth.baseUrl) });
    if (r.ok) {
      const q = r.quota;
      const i = q.interval;
      const w = q.weekly;
      process.stdout.write(
        `5 小时窗口   : ${new Date(i.startAt).toLocaleString()} → ${new Date(i.endAt).toLocaleString()}` +
          `  ${isWindowExhausted(i) ? '✘ 已用尽' : `✔ 剩余 ${i.percent ?? '?'}%`}\n`
      );
      process.stdout.write(
        `周窗口       : ${new Date(w.startAt).toLocaleString()} → ${new Date(w.endAt).toLocaleString()}` +
          `  ${isWindowExhausted(w) ? '✘ 已用尽' : `✔ 剩余 ${w.percent ?? '?'}%`}\n`
      );
      if (q.exhausted && q.resetAt) {
        process.stdout.write(`额度恢复      : ${new Date(q.resetAt).toLocaleString()}（${q.blockedBy}）\n`);
      }
    } else {
      process.stdout.write(`额度查询      : ✘ ${r.error?.message || '失败'}\n`);
    }
  }

  const projectsDir = claudeProjectsDir();
  process.stdout.write(`会话目录      : ${projectsDir} ${existsSync(projectsDir) ? '✔' : '✘ 不存在'}\n`);

  const cwd = process.cwd();
  const found = findLatestSessionId(cwd);
  process.stdout.write(`当前目录会话  : ${cwd}\n`);
  process.stdout.write(`  → ${found.sessionId || '未找到'} ${found.scope ? `(范围: ${found.scope})` : ''}\n`);
  if (found.scope === 'ancestor' && found.scopeDir) {
    process.stdout.write(`  ↑ 在上级目录 ${found.scopeDir} 下找到\n`);
  }

  const state = loadState();
  process.stdout.write(`上次成功      : ${state.lastSuccessAt ? new Date(state.lastSuccessAt).toLocaleString() : '无'}\n`);
  process.stdout.write(`累计轮次      : ${state.totalRuns} 轮，等待 ${state.totalWaits} 次\n`);
  if (!binPath) {
    process.stdout.write(`\n已搜索的目录（找不到时逐个排查）:\n`);
    for (const d of searchDirs().slice(0, 12)) process.stdout.write(`  ${d}\n`);
    process.stdout.write(`  … 共 ${searchDirs().length} 个\n`);
  }
  process.stdout.write('\n提示: mmr quota 单独查额度；mmr --dry-run 看看将要执行什么命令。\n');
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
    // 支持 minimax.baseUrl 这样的点号路径，落到嵌套对象里。
    const parts = key.split('.').filter(Boolean);
    if (parts.length > 1) {
      let node = config;
      for (const p of parts.slice(0, -1)) {
        if (!isPlainObject(node[p])) node[p] = {};
        node = node[p];
      }
      node[parts[parts.length - 1]] = parsed;
    } else {
      config[key] = parsed;
    }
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
  const state = loadState();

  if (!sessionId) {
    const found = findLatestSessionId(cwd);
    if (found.sessionId) {
      if (found.scope === 'global' && !opts['allow-global']) {
        // 全局最近的那个很可能属于别的项目。恢复错会话 = 等几小时后跑错活，
        // 所以这里必须让用户点头，而不是默默替他决定。
        log.error('当前目录和它的上级目录里都没有会话记录。');
        log.error(`全局最近的一个会话是 ${found.sessionId}（来自 ${found.scopeDir}），但它可能属于别的项目。`);
        log.error('确实要用它：mmr resume --session ' + found.sessionId);
        log.error('或者明确同意用全局最近的：mmr resume --allow-global');
        return { status: 'no-session' };
      }
      sessionId = found.sessionId;
      const where =
        found.scope === 'global'
          ? '（全局最近的一个，注意它可能不属于当前项目）'
          : found.scope === 'ancestor'
            ? `（在上级目录 ${found.scopeDir} 下找到的）`
            : '';
      log.info(`自动定位会话 ${sessionId}${where}`);
    } else if (state.sessionId && state.cwd === cwd) {
      // 当前目录没有记录，但上次在**同一个目录**跑过 → 沿用那个会话。
      // 这就是「等几小时被 Ctrl+C 打断后再跑一次还能接上」的实现。
      sessionId = state.sessionId;
      log.info(`沿用上次在这个目录用过的会话 ${sessionId}`);
    } else {
      log.warn(`没找到可恢复的会话（${found.reason || '无记录'}），将使用 --continue 恢复最近一次`);
    }
  }

  const agent = getAgent(config);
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
      case 'quota':
        await cmdQuota(opts, config);
        break;
      case 'setup':
        cmdSetup(config);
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
