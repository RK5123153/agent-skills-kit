---
name: asset-library
description: 读写本机器人自己的生图资产库（<库目录>）：查图、看图、把生成好的图片登记进库。当需要找以前生成的图、给图片打标签备注、或把新生成的图入库时使用；不用于在面板里生图（那是人的操作）。
---

# 本机器人的生图资产库

> 复制本模板到机器人的 `skills/asset-library/SKILL.md`，把 `<库目录>`、`<技能目录>`、`<机器人名>` 换成实际值。

## 库在哪

**`<库目录>`** —— 只读写这一个。别的机器人的库不要碰；本机器人也**不改动插件的全局指针**（那是面板给人用的）。

## 怎么查、怎么看

```bash
node "<技能目录>/scripts/asset-lib.mjs" list --root "<库目录>"            # 列出全部
node "<技能目录>/scripts/asset-lib.mjs" list --root "<库目录>" --q 关键词  # 按提示词/备注/文件名/标签搜
node "<技能目录>/scripts/asset-lib.mjs" path --root "<库目录>" --id <id>  # 取图片的绝对路径
```

`list` 每行是 `id ⇥ 相对路径 ⇥ 宽x高 ⇥ 模型 ⇥ 提示词 ⇥ 标签`。拿到 `path` 的输出后，用文件读取工具直接看图。

## 怎么登记一张图

自己用别的手段生图之后，把成品登记进库：

```bash
node "<技能目录>/scripts/asset-lib.mjs" register --root "<库目录>" --file <图片> \
  --prompt "提示词" --model "模型名" --tags "标签1,标签2" --note "备注" --source comfyui
```

- 只支持 PNG 与 JPEG。
- `--source` 填 `comfyui`（本地）或 `cloud`（云端）。
- 登记后输出 JSON，`id` 与 `file` 记下来，以后用 `path` 取图。

## 规矩

1. **只碰 `<库目录>`。** 命令里 `--root` 永远是它；不要因为"想看看别的库"就换参数。
2. **不碰全局指针。** 不写 `location.json`、不设 `IMAGE_ASSETS_ROOT`、不在面板里点「只切换」「整库搬迁」「回到默认」。
3. **库不在系统盘。** 脚本默认拒绝系统盘上的库目录。
4. 面板里生成的图不需要登记——它本来就落在指针指向的库里。
