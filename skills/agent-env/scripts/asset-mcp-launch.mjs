#!/usr/bin/env node
// 资产库 MCP 启动器：把库目录钉进子进程的环境变量，再原样透传 stdio 启动插件的 server.mjs。
//
// 用途：给每个机器人配一个**只看得见自己库**的 MCP 实例。插件的 server.mjs 取根目录的顺序是
// 「自己进程的 IMAGE_ASSETS_ROOT > 全局指针 location.json > 出厂默认」，所以只要在启动它之前
// 把 IMAGE_ASSETS_ROOT 设成这个机器人的库，它的状态、搜索、读取就都落在这个库里。
//
// 登记（只有这个机器人拿到这组工具）：
//   orca bot tools add "node <本脚本> --root <这个机器人的库目录>" --name asset-library --bot <机器人名>
//
// 参数：
//   --root <库目录>      必填。这个实例能看到的库。
//   --server <server.mjs> 可选。插件的 MCP 入口；默认自动发现（插件升级换了目录名也不用改）。
//
// 注意：本脚本自己**不向 stdout 写任何东西**——stdout 是 MCP 的 JSON-RPC 通道。

import { spawn } from 'node:child_process'
import path from 'node:path'
import { findPluginDir, MCP_SERVER, resolveLibraryRoot } from './asset-plugin.mjs'

const argv = process.argv.slice(2)
const opt = (k) => {
  const i = argv.indexOf('--' + k)
  return i >= 0 ? argv[i + 1] : undefined
}

let root
try {
  root = resolveLibraryRoot(opt('root') || process.env.ASSET_LIBRARY_ROOT, argv.includes('--allow-system-drive'))
} catch (e) {
  process.stderr.write(String(e.message || e) + '\n')
  process.exit(2)
}

const server = opt('server') || (() => {
  const dir = findPluginDir(undefined, MCP_SERVER)
  return dir ? path.join(dir, MCP_SERVER) : null
})()
if (!server) {
  process.stderr.write('找不到插件的 mcp/server.mjs。用 --server <路径> 指定，或设 MAGIC_RAW_PICTURE_ROOT。\n')
  process.exit(2)
}

const child = spawn(process.execPath, [server], {
  stdio: 'inherit',
  env: { ...process.env, IMAGE_ASSETS_ROOT: root },
})
child.on('error', (e) => {
  process.stderr.write(String(e?.message || e) + '\n')
  process.exit(1)
})
child.on('exit', (code, signal) => {
  process.exit(signal ? 1 : (code ?? 0))
})
