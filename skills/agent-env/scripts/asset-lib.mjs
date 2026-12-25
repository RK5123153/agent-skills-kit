#!/usr/bin/env node
// 资产库命令行：读写**指定**的库目录，不碰插件的全局指针。
//
// 用法：
//   node asset-lib.mjs list     --root <库目录> [--q 关键词] [--tag 标签] [--limit N]
//   node asset-lib.mjs path     --root <库目录> --id <资产 id>
//   node asset-lib.mjs register --root <库目录> --file <图片> [--prompt 文本] [--model 名称]
//                               [--tags a,b] [--note 文本] [--source comfyui|cloud] [--interface-name 名称]
//
// 通用参数：
//   --plugin <目录>        插件的版本目录或插件 id 目录；默认自动发现
//   --allow-system-drive   允许库目录在系统盘（默认拒绝）
//
// 为什么格式一定兼容：读写都调用插件自带的 src/shared/资产库.js 里的
// scanAssets / findAsset / saveAsset——索引记录的字段、id 规则、文件命名规则与面板完全一致。
//
// 库目录结构（由插件的 ensureLibrary 建）：
//   <库>/图片/  <库>/索引/<id>.json  <库>/运行时/  <库>/配置/

import fs from 'node:fs'
import path from 'node:path'
import { findPluginDir, loadAssetModule, resolveLibraryRoot } from './asset-plugin.mjs'

const USAGE = `用法：
  node asset-lib.mjs list     --root <库目录> [--q 关键词] [--tag 标签] [--limit N]
  node asset-lib.mjs path     --root <库目录> --id <资产 id>
  node asset-lib.mjs register --root <库目录> --file <图片> [--prompt 文本] [--model 名称]
                              [--tags a,b] [--note 文本] [--source comfyui|cloud] [--interface-name 名称]
通用：--plugin <目录>  --allow-system-drive`

function parseArgs(argv) {
  const out = { _: [] }
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i]
    if (!a.startsWith('--')) { out._.push(a); continue }
    const key = a.slice(2)
    const next = argv[i + 1]
    if (next === undefined || next.startsWith('--')) out[key] = true
    else { out[key] = next; i++ }
  }
  return out
}

function die(msg, code = 2) {
  process.stderr.write(msg + '\n')
  process.exit(code)
}

/** 认 PNG / JPEG 并读出宽高（插件只收这两种）。 */
function sniffImage(buf) {
  if (buf.length > 26 && buf[0] === 0x89 && buf[1] === 0x50 && buf[2] === 0x4e && buf[3] === 0x47) {
    const colorType = buf[25]
    return {
      format: 'png',
      width: buf.readUInt32BE(16),
      height: buf.readUInt32BE(20),
      alpha: colorType === 4 || colorType === 6,
    }
  }
  if (buf.length > 4 && buf[0] === 0xff && buf[1] === 0xd8) {
    let i = 2
    while (i + 9 < buf.length) {
      if (buf[i] !== 0xff) { i++; continue }
      const marker = buf[i + 1]
      if (marker === 0xd8 || marker === 0x01 || (marker >= 0xd0 && marker <= 0xd7)) { i += 2; continue }
      const len = buf.readUInt16BE(i + 2)
      const isSof = marker >= 0xc0 && marker <= 0xcf && marker !== 0xc4 && marker !== 0xc8 && marker !== 0xcc
      if (isSof) {
        return { format: 'jpeg', width: buf.readUInt16BE(i + 7), height: buf.readUInt16BE(i + 5), alpha: false }
      }
      if (len < 2) break
      i += 2 + len
    }
  }
  return null
}

const args = parseArgs(process.argv.slice(2))
const cmd = args._[0]
if (!cmd || args.help || cmd === 'help') {
  process.stdout.write(USAGE + '\n')
  process.exit(cmd ? 0 : 2)
}

let root
try {
  root = resolveLibraryRoot(args.root, args['allow-system-drive'])
} catch (e) {
  die(String(e.message || e))
}

const pluginDir = findPluginDir(args.plugin)
if (!pluginDir) {
  die('找不到 Magic Raw Picture 插件（内含 src/shared/资产库.js）。用 --plugin <目录> 指定，或设 MAGIC_RAW_PICTURE_ROOT。')
}
const mod = await loadAssetModule(pluginDir)

if (cmd === 'list') {
  const { assets, warnings } = mod.scanAssets(root)
  let list = assets
  if (args.tag && args.tag !== true) {
    const tag = String(args.tag)
    list = list.filter((a) => Array.isArray(a.tags) && a.tags.includes(tag))
  }
  if (args.q && args.q !== true) {
    const needle = String(args.q).toLowerCase()
    list = list.filter((a) =>
      [a.prompt, a.note, a.file, ...(a.tags || [])]
        .some((s) => typeof s === 'string' && s.toLowerCase().includes(needle)))
  }
  const limit = Math.max(1, Math.min(200, Number(args.limit) || 50))
  for (const a of list.slice(0, limit)) {
    process.stdout.write([
      a.id,
      a.file,
      `${a.width || '?'}x${a.height || '?'}`,
      a.model || '',
      (a.prompt || '').replace(/\s+/g, ' ').slice(0, 60),
      (a.tags || []).join(','),
    ].join('\t') + '\n')
  }
  process.stdout.write(`共 ${list.length} 张（库：${root}），显示前 ${Math.min(limit, list.length)}\n`)
  for (const w of warnings) process.stderr.write('警告：' + w + '\n')
  process.exit(0)
}

if (cmd === 'path') {
  if (!args.id || args.id === true) die('缺少 --id <资产 id>')
  const rec = mod.findAsset(root, String(args.id))
  if (!rec) die(`资产不存在：${args.id}`, 1)
  process.stdout.write(path.join(root, rec.file) + '\n')
  process.exit(0)
}

if (cmd === 'register') {
  if (!args.file || args.file === true) die('缺少 --file <图片>')
  const file = path.resolve(String(args.file))
  if (!fs.existsSync(file)) die(`图片不存在：${file}`)
  const bytes = fs.readFileSync(file)
  const info = sniffImage(bytes)
  if (!info) die('只支持 PNG 与 JPEG（插件入库时也只认这两种）')
  const source = args.source === 'comfyui' ? 'comfyui' : 'cloud'
  const record = {
    sessionId: null,
    sessionTitle: null,
    projectDirectory: null,
    prompt: args.prompt && args.prompt !== true ? String(args.prompt) : '',
    model: args.model && args.model !== true ? String(args.model) : '',
    apiSize: '',
    requestedSize: '',
    width: info.width,
    height: info.height,
    format: info.format,
    alpha: info.alpha,
    source,
    interfaceId: '',
    interfaceName: args['interface-name'] && args['interface-name'] !== true ? String(args['interface-name']) : '',
    interfaceKind: source === 'comfyui' ? 'local' : 'cloud',
    baseUrl: '',
    endpoint: '',
    workflow: '',
    referenceIds: [],
    references: [],
    usage: null,
    tags: args.tags && args.tags !== true
      ? String(args.tags).split(',').map((s) => s.trim()).filter(Boolean)
      : [],
    note: args.note && args.note !== true ? String(args.note) : '',
  }
  const saved = mod.saveAsset(root, bytes, record)
  process.stdout.write(JSON.stringify({
    id: saved.id,
    file: saved.file,
    width: saved.width,
    height: saved.height,
    format: saved.format,
    bytes: saved.bytes,
    tags: saved.tags,
    root,
  }, null, 2) + '\n')
  process.exit(0)
}

die(`未知子命令：${cmd}\n\n${USAGE}`)
