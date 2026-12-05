/**
 * 可执行文件解析。
 *
 * 为什么必须自己解析：Windows 的 CreateProcess 只会在 PATH 里找「名字 + .exe」，
 * 不会做 PATHEXT 解析。而 npm 全局装的 CLI（claude.cmd / mcode.cmd / npm.cmd…）
 * 都是 .cmd shim，直接 spawn('claude') 会 ENOENT。
 *
 * Node 本身能执行 .cmd/.bat（它会自动改写成 cmd.exe /d /s /c），
 * 但前提是得给出带扩展名的完整路径。所以这里先把名字解析成完整路径再交给 spawn。
 *
 * 顺带一提：这正是很多「在 Windows 上跑不通、在 Linux 上好好的」脚本的病根。
 */
import { existsSync, readdirSync } from 'node:fs';
import { join, isAbsolute, dirname } from 'node:path';
import { spawnSync } from 'node:child_process';
import { homedir } from 'node:os';

/**
 * 除 PATH 之外还值得找的地方。
 *
 * 为什么要额外找：nvm-windows 切换 node 版本时，会把旧版本全局目录里的 shim
 * 重命名成 xxx.exe.nvm-retired-<hash>，同时把 npm 全局前缀指向新版本目录。
 * 结果就是「明明装过，命令却凭空消失」——PATH 里确实没有它。
 * 这时候 node 自己的目录、以及几个约定俗成的全局 bin 目录仍可能有货。
 */
export function fallbackDirs(env = process.env) {
  const home = homedir();
  const dirs = [];
  // node 可执行文件所在目录（npm 全局前缀通常就是它）
  try {
    dirs.push(dirname(process.execPath));
  } catch {
    /* ignore */
  }
  dirs.push(
    join(home, '.npm-global', 'bin'),
    join(home, '.local', 'bin'),
    join(home, 'bin'),
    join(home, 'AppData', 'Roaming', 'npm'),
    join(home, 'AppData', 'Roaming', 'nodejs', 'bin')
  );
  return [...new Set(dirs)];
}

/** 列出所有会被搜索的目录，doctor 里展示出来便于排查。 */
export function searchDirs(env = process.env) {
  const isWin = process.platform === 'win32';
  const fromPath = (env.PATH || '').split(isWin ? ';' : ':').filter(Boolean);
  return [...new Set([...fromPath, ...fallbackDirs(env)])];
}

export function resolveExecutable(bin, env = process.env) {
  if (!bin) return null;

  // 已经带了路径分隔符或绝对路径：直接用，只做存在性检查。
  if (bin.includes('/') || bin.includes('\\') || isAbsolute(bin)) {
    return existsSync(bin) ? bin : null;
  }

  const isWin = process.platform === 'win32';
  const exts = isWin
    ? (env.PATHEXT || '.COM;.EXE;.BAT;.CMD').split(';').map((e) => e.trim()).filter(Boolean)
    : [''];

  for (const d of searchDirs(env)) {
    for (const ext of exts) {
      const p = join(d, bin + ext);
      try {
        if (existsSync(p)) return p;
      } catch {
        /* 路径非法或无权限，跳过 */
      }
    }
  }
  return null;
}

/**
 * 找 nvm 退役的 shim：claude.exe.nvm-retired-xxxx 之类。
 * 找到就能给用户一句人话诊断：「不是没装，是 node 版本切换时被 nvm 改名了」。
 */
export function findRetiredShim(bin, env = process.env, dirsOverride = null) {
  if (!bin) return null;
  // 退役的 shim 往往留在「旧的全局 bin 目录」里，而那个目录可能只在 PATH 中，
  // 所以 PATH 也要一起搜。
  const isWin = process.platform === 'win32';
  const fromPath = (env.PATH || '').split(isWin ? ';' : ':').filter(Boolean);
  const dirs = dirsOverride || [
    ...new Set([...fromPath, dirname(process.execPath), ...fallbackDirs(env)]),
  ];
  for (const d of [...new Set(dirs)]) {
    let entries;
    try {
      entries = readdirSync(d);
    } catch {
      continue;
    }
    const hit = entries.find(
      (f) => f.startsWith(`${bin}.`) && f.includes('.nvm-retired-')
    );
    if (hit) return join(d, hit);
  }
  return null;
}

/**
 * cmd.exe 的参数转义。
 * cmd 的引号规则和 POSIX shell 不一样：带空格或特殊字符的参数要用双引号包住，
 * 内部的 " 要写成 ""。
 */
function quoteCmdArg(s) {
  const str = String(s);
  if (str === '') return '""';
  if (!/[\s&|<>^()%!"]/.test(str)) return str;
  return '"' + str.replace(/"/g, '""') + '"';
}

/**
 * 组装出可以直接交给 spawn 的命令。
 *
 * 为什么不能只靠 Node 的自动处理：Node 只在扩展名是小写 .cmd/.bat 时才会
 * 改写成 cmd.exe /d /s /c，而 npm 装出来的 shim 是 claude.CMD（大写），
 * 于是 Node 试图直接 CreateProcess 一个批处理文件 → EINVAL。
 *
 * 这里自己判断扩展名（忽略大小写），并用 Windows 惯用的双层引号形式拼命令行：
 *   cmd.exe /d /s /c ""C:\path\to\file.cmd" arg1 arg2"
 */
export function buildSpawn(bin, args = [], env = process.env) {
  const resolved = resolveExecutable(bin, env) || bin;
  const isWin = process.platform === 'win32';

  if (isWin && /\.(cmd|bat)$/i.test(resolved)) {
    const comspec = env.ComSpec || env.COMSPEC || 'cmd.exe';
    const line = [resolved, ...args].map(quoteCmdArg).join(' ');
    return {
      command: comspec,
      args: ['/d', '/s', '/c', `"${line}"`],
      windowsVerbatimArguments: true,
      resolved,
    };
  }

  return { command: resolved, args: [...args], windowsVerbatimArguments: false, resolved };
}

/**
 * 同步执行一条命令，自动处理 Windows 的 .cmd/.bat 兼容问题。
 * 统一走这里，免得各处各写一份 spawn 又各踩一遍坑。
 */
export function runSync(bin, args = [], opts = {}) {
  const cmd = buildSpawn(bin, args, opts.env || process.env);
  return spawnSync(cmd.command, cmd.args, {
    encoding: 'utf8',
    timeout: opts.timeout ?? 20000,
    windowsHide: true,
    windowsVerbatimArguments: cmd.windowsVerbatimArguments,
    cwd: opts.cwd,
  });
}
