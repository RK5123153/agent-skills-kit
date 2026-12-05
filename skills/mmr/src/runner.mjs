/**
 * 续跑主循环。
 *
 * 流程：
 *   启动 agent → 透传它的输出（用户要看到 agent 在干什么）→ 分类失败原因
 *   → 额度耗尽：算出窗口重置时刻，长等待，再起同一个会话
 *   → 瞬时故障：短退避重试
 *   → 其它：把原始输出原样还回去，交给人判断
 */
import { spawn } from 'node:child_process';
import { classify, extractResetHint, unclassifiedTail } from './detect.mjs';
import { computeResetAt, formatDuration, sleep } from './reset.mjs';
import { probeQuota } from './probe.mjs';
import { log } from './logger.mjs';
import { updateState } from './state.mjs';
import { resolveExecutable, buildSpawn, findRetiredShim } from './which.mjs';

const TAIL_LIMIT = 64 * 1024; // 只保留末尾 64KB 用于分类，够用且不占内存

/**
 * 跑一次 agent，把输出实时透传出去，同时留下尾部用于分类。
 * 不直接 inherit：那样就抓不到错误文本了。
 */
export function runAgentOnce({ bin, args, cwd, env, signal, onSpawn }) {
  return new Promise((resolve) => {
    // Windows 下必须把命令组装对，否则会撞上两种经典故障：
    //   spawn('claude') → ENOENT（CreateProcess 不做 PATHEXT 解析，npm shim 是 .cmd）
    //   spawn('claude.CMD') → EINVAL（Node 只认小写扩展名的自动改写）
    const cmd = buildSpawn(bin, args);
    const child = spawn(cmd.command, cmd.args, {
      cwd,
      env: { ...process.env, ...env },
      stdio: ['ignore', 'pipe', 'pipe'],
      windowsHide: true,
      windowsVerbatimArguments: cmd.windowsVerbatimArguments,
    });
    onSpawn?.(child);

    let stdout = '';
    let stderr = '';
    const cap = (buf, chunk) => {
      const next = buf + chunk;
      return next.length > TAIL_LIMIT ? next.slice(-TAIL_LIMIT) : next;
    };

    child.stdout.on('data', (d) => {
      stdout = cap(stdout, d);
      process.stdout.write(d);
    });
    child.stderr.on('data', (d) => {
      stderr = cap(stderr, d);
      process.stderr.write(d);
    });

    let killedBySignal = false;
    const onAbort = () => {
      killedBySignal = true;
      child.kill('SIGTERM');
      // 给一点时间优雅退出，超时就强杀。
      setTimeout(() => {
        if (!child.killed) child.kill('SIGKILL');
      }, 3000).unref?.();
    };
    signal?.addEventListener?.('abort', onAbort, { once: true });

    child.on('error', (err) => {
      signal?.removeEventListener?.('abort', onAbort);
      resolve({ code: -1, stdout, stderr, spawnError: err.message });
    });
    child.on('close', (code) => {
      signal?.removeEventListener?.('abort', onAbort);
      resolve({ code: code ?? 0, stdout, stderr, killedBySignal });
    });
  });
}

function backoffMs(config, attempt) {
  const list = config.transientBackoffSeconds || [5, 15, 45, 120];
  const sec = list[Math.min(attempt, list.length - 1)];
  return sec * 1000;
}

/**
 * @param {object} o
 * @param {object} o.config   配置
 * @param {object} o.state    状态
 * @param {object} o.agent    适配器
 * @param {string|null} o.sessionId
 * @param {string} o.prompt
 * @param {string} o.cwd
 * @param {boolean} o.once        只跑一次，不重试
 * @param {boolean} o.dryRun       只打印将要执行的命令
 * @param {AbortSignal} o.signal
 */
export async function runLoop({
  config,
  state,
  agent,
  sessionId = null,
  prompt,
  cwd,
  once = false,
  dryRun = false,
  signal,
  statePath,
}) {
  /** 失败时把原始输出尾巴存下来，供 mmr learn 分析。 */
  const rememberFailure = (stdout, stderr) => {
    const tail = unclassifiedTail(stdout, stderr);
    state = updateState(state, { lastErrorTail: tail, lastFailureAt: Date.now() }, statePath);
    return tail;
  };

  let attempt = 0;
  let bare429Count = 0;
  let suspectCount = 0;
  let unknownCount = 0;

  for (;;) {
    if (signal?.aborted) {
      log.warn('已中止');
      return { status: 'aborted' };
    }

    const args = agent.buildArgs({ sessionId, prompt });
    const display = [agent.bin, ...args].map((a) => (a.includes(' ') ? JSON.stringify(a) : a)).join(' ');
    if (dryRun) {
      log.info(`[dry-run] 将执行: ${display}`);
      log.info(`[dry-run] 工作目录: ${cwd}`);
      return { status: 'dry-run', command: display };
    }

    attempt += 1;
    log.info(`第 ${attempt} 轮启动 agent${sessionId ? `（会话 ${sessionId}）` : ''}`);
    log.debug(`命令: ${display}`);

    const result = await runAgentOnce({ bin: agent.bin, args, cwd, signal });
    const { code, stdout, stderr } = result;

    if (result.spawnError) {
      // 启动失败最常见的原因是可执行文件不在 PATH，或者路径写错了。
      log.error(`agent 启动失败: ${result.spawnError}`);
      log.error(`  可执行文件: ${agent.bin}`);
      const retired = findRetiredShim(agent.bin);
      if (retired) {
        // nvm 切 node 版本时会把旧 shim 改名，这就是「命令凭空消失」的真正原因。
        log.error(`  找到 nvm 退役的同款 shim: ${retired}`);
        log.error(`  说明 node 版本切换过，${agent.bin} 没有装到当前版本。`);
        log.error(`  修复: npm i -g @anthropic-ai/claude-code   （或用 agentBin 指定绝对路径）`);
      } else {
        log.error(`  确认它在 PATH 里，或用配置项 agentBin 指定绝对路径（mmr doctor 可自查）。`);
      }
      return { status: 'spawn-error', error: result.spawnError };
    }

    if (code === 0 && !result.killedBySignal) {
      state = updateState(
        state,
        { lastSuccessAt: Date.now(), totalRuns: state.totalRuns + 1, sessionId, cwd, agent: agent.id },
        statePath
      );
      log.info('agent 正常结束，任务完成');
      return { status: 'done', attempts: attempt };
    }

    if (once) {
      log.warn('--once 模式，不重试');
      return { status: 'failed-once', code, output: rememberFailure(stdout, stderr) };
    }

    if (attempt > (config.maxRetries ?? 20)) {
      log.error(`已达到最大重试次数 ${config.maxRetries}，放弃`);
      return { status: 'max-retries', code, output: rememberFailure(stdout, stderr) };
    }

    const verdict = classify({ exitCode: code, stdout, stderr }, config.extraQuotaPatterns || []);
    const resetHint = extractResetHint(`${stdout}\n${stderr}`, verdict.errorInfo);
    let effective = verdict.kind;

    // 升级规则：不确定的信号，连续出现就当额度耗尽处理。
    if (effective === 'suspect') {
      suspectCount += 1;
      if (suspectCount >= 2) {
        effective = 'quota';
        log.warn(`疑似额度问题连续出现 ${suspectCount} 次，升级为额度耗尽处理`);
      }
    } else {
      suspectCount = 0;
    }

    if (effective === 'bare429') {
      bare429Count += 1;
      const threshold = config.bare429EscalateAfter ?? 3;
      if (bare429Count >= threshold) {
        effective = 'quota';
        log.warn(`连续 ${bare429Count} 次 429，升级为额度耗尽处理`);
      }
    } else {
      bare429Count = 0;
    }

    if (effective === 'unknown') {
      unknownCount += 1;
      if (unknownCount >= 2) {
        log.error('连续两次无法分类的失败，停止重试。以下是 agent 的原始输出：');
        const tail = rememberFailure(stdout, stderr);
        process.stderr.write(tail + '\n');
        log.error('提示: 跑一次 mmr learn 可以把这段报错变成识别规则。');
        return { status: 'unknown-error', code, output: tail };
      }
    } else {
      unknownCount = 0;
    }

    if (effective === 'quota') {
      const probe = await probeQuota(config);
      const reset = computeResetAt({
        now: Date.now(),
        windowMinutes: config.windowMinutes,
        bufferMinutes: config.bufferMinutes,
        maxWaitMinutes: config.maxWaitMinutes,
        minWaitSeconds: config.minWaitSeconds,
        lastSuccessAt: state.lastSuccessAt,
        resetHint,
        probeResetAt: probe?.resetAt || null,
      });

      if (reset.exceedsMaxWait) {
        log.error(
          `预计需要等待 ${formatDuration(reset.waitMs)}，超过单次上限 ${config.maxWaitMinutes} 分钟。` +
            `可用 --max-wait ${Math.ceil(reset.waitMs / 60000)} 放宽，或改用其它 provider。`
        );
        return { status: 'exceeds-max-wait', waitMs: reset.waitMs };
      }

      log.warn(
        `额度耗尽（判定依据: ${verdict.matched[0] || 'n/a'}）。` +
          `预计 ${formatDuration(reset.waitMs)} 后额度恢复（推算依据: ${reset.source}）。`
      );
      state = updateState(state, { lastFailureAt: Date.now(), totalWaits: state.totalWaits + 1 }, statePath);

      try {
        await sleep(reset.waitMs, {
          signal,
          onTick: (waited, total) => {
            if (waited % 60000 === 0) {
              log.info(`等待中…剩余 ${formatDuration(total - waited)}`);
            }
          },
        });
      } catch {
        log.warn('等待被中断');
        return { status: 'aborted' };
      }
      log.info('等待结束，重新启动 agent 继续同一个会话');
      continue;
    }

    // 瞬时故障：短退避。
    const wait = backoffMs(config, attempt - 1);
    log.warn(`判定为瞬时故障（${verdict.matched[0] || 'n/a'}），${formatDuration(wait)} 后重试`);
    try {
      await sleep(wait, { signal });
    } catch {
      return { status: 'aborted' };
    }
  }
}
