# agent-skills-kit

面向 Claude Code 与其它 coding agent 的技能集。

[English](./README.md) · 中文

目录：[技能](#技能) · [安装](#安装) · [兼容性](#兼容性) · [贡献](#贡献) · [许可证](#许可证)

## 技能

### mmr

分类：开发工具 / 会话恢复

适合：agent 跑到一半被服务商的额度窗口打断；以及把「额度耗尽」和「普通限流」区分开——两者表面上都是 429/5xx。

`mmr` 先判定失败类型，再决定是等窗口重置还是短暂退避，最后通过 `claude -p --resume <id>` 恢复**同一个会话**。它由一个零依赖的 Node CLI 与一个教会 agent 主动调用它的技能组成。

要点：

- **区分额度耗尽与瞬时故障** —— 中英文错误文案、JSON 错误体、`retry-after` / `reset_at` 提示分别判定；只有真正的额度耗尽才值得等几小时。
- **恢复同一会话** —— 进度、状态与 transcript 都在磁盘上被打断的任务得以延续，而不是从头再来。
- **可插拔的额度探测器** —— 指向可信的用量 API 后，重置时间就是精确值，而不是滚动窗口估算。
- **中断不丢状态** —— `Ctrl+C` 可随时中止等待，会话不丢；重跑就接上。
- **不装技能也能用** —— `mmr resume` 独立可用，技能只是让 agent 更主动地想到它。

链接：[README](./skills/mmr/README.md) · [SKILL.md](./skills/mmr/SKILL.md) · 下载 v0.2.0 .zip https://github.com/RK5123153/agent-skills-kit/releases/download/mmr-v0.2.0/mmr-0.2.0.zip

### md-note-writer

分类：写作 / Markdown 笔记

适合：把一个主题、一批素材或一份参考文档，做成读者能照着做、能回头查的学习笔记、教学文档、教程、部署笔记或速查表。

`md-note-writer` 是一项**模型调用的能力**：请求命中描述时 Claude 自行加载它。它不是模板合集，而是「写作方法论 + 协作流程」：先按目标分流到五种笔记类型之一，动笔前核验事实，按固定骨架起草，跑一遍确定性自检，最后在交付检查点停下来汇报。

要点：

- **五种笔记类型各有独立提示词与骨架** —— 原理剖析型、上手教程型、部署编排型、速查对照型、概念梳理型。按**目标**选类型，不按话题选。
- **一套统一的写作规范** —— 中文数字章、`X.Y` 小节、显式锚点跳转、书面语、不写跨节引用、不加装饰性冗余。
- **确定性自检** —— 纯标准库脚本在交付前校验目录与标题是否一一对应、锚点是否唯一、GFM 表格列数、禁用措辞、代码围栏语言标注与 Mermaid 保留字。
- **事实纪律** —— 参考文档只取结构；命令先实测；配置键对照上游 schema；无法验证的结论明确标注。
- **可移植优先** —— 不含机器专属路径、项目名与写死的环境，给的是方法而不是某台电脑的结论。
- **渐进披露** —— 常驻上下文里的只有描述；正文命中后加载；`references/`、`assets/`、`scripts/` 按需读取。

链接：[README](./skills/md-note-writer/README.md) · [SKILL.md](./skills/md-note-writer/SKILL.md) · 下载 v1.0.0 .zip https://github.com/RK5123153/agent-skills-kit/releases/download/md-note-writer-v1.0.0/md-note-writer-1.0.0.zip

## 安装

| # | 方式 | 适合 | 版本锁定 |
| --- | --- | --- | --- |
| A | skills CLI（`npx skills add`） | 任意 agent，一行安装，可只取一个技能 | 可用 tag URL 锁定 |
| B | Claude Code 插件市场 | 想订阅技能包的用户 | 可锁定 |
| C | Releases 的 `.zip` | CI、离线环境、需要可复现安装 | 锁定且带 SHA-256 |
| D | 手动复制 | 本地改造技能本身 | 不锁定，跟随主干 |
| E | git submodule | 内嵌进更大的项目并跟踪上游 | 可按 tag 锁定 |

### 方式 A · skills CLI

```bash
# 装整个技能集
npx skills add RK5123153/agent-skills-kit

# 只装一个技能
npx skills add RK5123153/agent-skills-kit -s md-note-writer

# 装到全局而不是当前项目
npx skills add RK5123153/agent-skills-kit -s mmr --global

# 指定目标 agent
npx skills add RK5123153/agent-skills-kit -s mmr -a claude-code
```

### 方式 B · Claude Code 插件市场

```bash
/plugin marketplace add RK5123153/agent-skills-kit
/plugin install mmr@agent-skills-kit
/plugin install md-note-writer@agent-skills-kit
```

### 方式 C · Releases 的 `.zip`

每次正式发布都产出不可变的 `.zip` 与 SHA-256 校验和。

```bash
SKILL=md-note-writer
VERSION=1.0.0

curl -fsSL -o "${SKILL}.zip" \
  "https://github.com/RK5123153/agent-skills-kit/releases/download/${SKILL}-v${VERSION}/${SKILL}-${VERSION}.zip"
curl -fsSL -o "${SKILL}.zip.sha256" \
  "https://github.com/RK5123153/agent-skills-kit/releases/download/${SKILL}-v${VERSION}/${SKILL}-${VERSION}.zip.sha256"
sha256sum -c "${SKILL}.zip.sha256"

# 解压到目标 agent 的技能目录
unzip -q "${SKILL}.zip" -d .claude/skills/   # 或 .agents/skills/、.codex/skills/、.opencode/skills/
```

`mmr` 另外发布到 npm —— `npm install -g mmr` —— 装完用 `mmr setup` 顺带把技能装上。

### 方式 D · 手动复制

```bash
git clone https://github.com/RK5123153/agent-skills-kit.git
cp -r agent-skills-kit/skills/md-note-writer your-project/.claude/skills/
```

### 方式 E · git submodule

```bash
git submodule add https://github.com/RK5123153/agent-skills-kit.git vendor/agent-skills-kit
ln -s ../../vendor/agent-skills-kit/skills/md-note-writer .claude/skills/md-note-writer
```

## 兼容性

| Agent / 运行时 | 技能目录 | 状态 |
| --- | --- | --- |
| Claude Code | `.claude/skills/<名称>/` | 已验证 |
| Claude.ai（网页版） | 设置 → Capabilities → Skills | 已验证 |
| Cursor | `.agents/skills/<名称>/` | 已验证 |
| Codex CLI | `.codex/skills/<名称>/` | 已验证 |
| Gemini CLI | 扩展清单 | 已验证 |
| OpenCode | `.opencode/skills/<名称>/` | 已验证 |

SKILL.md 格式本身就是可移植的：把目录复制进对应 agent 扫描的路径即可。两处降级要提前知道 —— 没有 shell 的 agent 跑不了 `scripts/check_note.py`（改用 `references/spec.md` 第 7.2 节的人工核对清单）；不能按需读取 `references/` 的 agent 需要把规范内容内联进正文。`mmr` 还额外需要 Node.js ≥ 18 与 `PATH` 上的 CLI。

## 贡献

维护者文档 —— 仓库布局、发布流程、版本规则、校验与排障 —— 见 [CONTRIBUTING.md](./CONTRIBUTING.md)。

```bash
npm test                                  # mmr 测试套件
python scripts/release.py --check         # 列出将被打包的文件
python scripts/release.py                 # 生成 dist/<技能>-<版本>.zip 与 .sha256
python scripts/sync_skill.py --status     # 对比仓库与本机安装目录
```

## 许可证

MIT © RK5123153
