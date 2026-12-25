// 找到 Magic Raw Picture 插件的版本目录，并加载它自带的资产库模块。
//
// 插件装在 `<Orca 数据目录>/plugins/<插件 id>/<内容哈希>/` 下，升级会换掉哈希目录名，
// 所以按「插件 id 目录 → 版本目录」两层找，取修改时间最新的一个；也可以用参数或环境变量直接指定。
//
// 这里的两个文件都是零依赖的 ESM：
//   src/shared/资产库.js   资产库的读写逻辑（scanAssets / findAsset / saveAsset …）
//   mcp/server.mjs         给 agent 用的只读 MCP 入口（stdin/stdout 上的 JSON-RPC）

import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { pathToFileURL } from 'node:url'

export const PLUGIN_ID = 'mivimcrs.magic-raw-picture'
export const ASSET_MODULE = path.join('src', 'shared', '资产库.js')
export const MCP_SERVER = path.join('mcp', 'server.mjs')

function pluginBases() {
  const bases = []
  if (process.platform === 'win32' && process.env.APPDATA) {
    bases.push(path.join(process.env.APPDATA, 'orca', 'plugins'))
  }
  if (process.env.XDG_CONFIG_HOME) bases.push(path.join(process.env.XDG_CONFIG_HOME, 'orca', 'plugins'))
  bases.push(path.join(os.homedir(), '.config', 'orca', 'plugins'))
  bases.push(path.join(os.homedir(), '.orca', 'plugins'))
  return bases
}

function newestVersionDir(idDir, rel) {
  if (!fs.existsSync(idDir)) return null
  const hits = fs.readdirSync(idDir, { withFileTypes: true })
    .filter((e) => e.isDirectory())
    .map((e) => path.join(idDir, e.name))
    .filter((p) => fs.existsSync(path.join(p, rel)))
    .sort((a, b) => fs.statSync(b).mtimeMs - fs.statSync(a).mtimeMs)
  return hits[0] || null
}

/**
 * 返回插件版本目录（里面含 rel 指定的文件），找不到返回 null。
 * @param {string|undefined} explicit 命令行给的目录（可以是版本目录，也可以是插件 id 目录）
 * @param {string} rel 要在版本目录里确认存在的相对路径
 */
export function findPluginDir(explicit, rel = ASSET_MODULE) {
  const tries = []
  if (explicit && explicit !== true) tries.push(String(explicit))
  if (process.env.MAGIC_RAW_PICTURE_ROOT) tries.push(process.env.MAGIC_RAW_PICTURE_ROOT)
  for (const base of pluginBases()) tries.push(path.join(base, PLUGIN_ID))
  for (const t of tries) {
    if (fs.existsSync(path.join(t, rel))) return path.resolve(t)
    const v = newestVersionDir(t, rel)
    if (v) return path.resolve(v)
  }
  return null
}

/** 动态加载插件的资产库模块（按文件 URL 导入，路径里有中文也没问题）。 */
export async function loadAssetModule(pluginDir) {
  return import(pathToFileURL(path.join(pluginDir, ASSET_MODULE)).href)
}

/** 库目录必须是绝对路径、不能落在系统盘（除非显式放行）。返回规范化后的路径或抛错。 */
export function resolveLibraryRoot(raw, allowSystemDrive) {
  if (!raw || raw === true) throw new Error('缺少 --root <库目录>')
  const root = path.resolve(String(raw))
  if (process.platform === 'win32' && !allowSystemDrive) {
    const sys = (process.env.SystemDrive || 'C:').toUpperCase()
    const up = root.toUpperCase()
    if (up === sys || up.startsWith(sys + path.sep)) {
      throw new Error(`库目录在系统盘（${sys}）上：${root}。资产库要放在目标盘；确实需要请加 --allow-system-drive`)
    }
  }
  return root
}
