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
import { existsSync } from 'node:fs';
import { join, isAbsolute } from 'node:path';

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
  const dirs = (env.PATH || '').split(isWin ? ';' : ':').filter(Boolean);

  for (const d of dirs) {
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
