#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""仓库级校验：元信息一致性 + 通用 Markdown 结构。

与各技能自带的领域校验（check_note.py / check_docs.py / check_brief.py …）分工明确：

    本脚本  —— 仓库骨架：manifest ↔ SKILL.md frontmatter ↔ marketplace ↔ 根 README；
               全部 Markdown 的通用结构（标题层级、表格列数、代码围栏、相对链接、锚点唯一）
    领域校验 —— 各技能自己产物的专属规范，由 scripts/check_all.py 分别调用

统一契约（见 shared/quality/script-contract.md）：
    用法   python scripts/check_skills.py [路径...]
    退出码 0 = 全部通过；非 0 = 有 ERROR
    输出   ERROR: <file>:<line>: <msg>   /   WARN: <file>:<line>: <msg>

用法：
    python scripts/check_skills.py                    # 校验整个仓库
    python scripts/check_skills.py skills/agent-env   # 只校验某个技能目录
"""

import json
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILLS_DIR = os.path.join(ROOT, "skills")
MARKETPLACE = os.path.join(ROOT, ".claude-plugin", "marketplace.json")
ROOT_READMES = ["README.md", "README.zh-CN.md"]

REQUIRED_MANIFEST_FIELDS = ["name", "version", "category", "description", "compat", "distribution"]
VALID_DISTRIBUTION = ("self-contained", "cli-backed")
KNOWN_AGENTS = ("claude-code", "cursor", "codex-cli", "opencode", "gemini-cli", "copilot-cli")
SKILL_MD_MAX_LINES = 200

errors = []
warnings = []


def err(path, line, msg):
    errors.append("%s:%s: %s" % (rel(path), line, msg))


def warn(path, line, msg):
    warnings.append("%s:%s: %s" % (rel(path), line, msg))


def rel(path):
    try:
        return os.path.relpath(path, ROOT).replace("\\", "/")
    except ValueError:
        return path


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


# ── 元信息一致性 ──────────────────────────────────────────────────────────────

def parse_frontmatter(text):
    """返回 (dict, 正文行起点)；没有 frontmatter 返回 ({}, 0)。"""
    if not text.startswith("---"):
        return {}, 0
    end = text.find("\n---", 3)
    if end < 0:
        return {}, 0
    block = text[3:end]
    data = {}
    key = None
    for line in block.splitlines():
        if not line.strip():
            continue
        m = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
        if m:
            key = m.group(1)
            data[key] = m.group(2).strip()
        elif key and line.startswith((" ", "\t")):
            data[key] = (data[key] + " " + line.strip()).strip()
    return data, text[: end + 4].count("\n")


def load_skills(scope):
    out = []
    if not os.path.isdir(SKILLS_DIR):
        return out
    for name in sorted(os.listdir(SKILLS_DIR)):
        d = os.path.join(SKILLS_DIR, name)
        if not os.path.isdir(d):
            continue
        if scope and name not in scope:
            continue
        if not os.path.exists(os.path.join(d, "manifest.json")):
            continue
        out.append((name, d))
    return out


def check_manifest(name, d):
    mpath = os.path.join(d, "manifest.json")
    try:
        manifest = json.loads(read(mpath))
    except Exception as exc:
        err(mpath, 1, "manifest.json 解析失败: %s" % exc)
        return None

    for f in REQUIRED_MANIFEST_FIELDS:
        if f not in manifest:
            err(mpath, 1, "manifest.json 缺少字段: %s" % f)
    if manifest.get("name") != name:
        err(mpath, 1, "manifest.name (%s) 与目录名 (%s) 不一致" % (manifest.get("name"), name))
    if manifest.get("distribution") not in VALID_DISTRIBUTION:
        err(mpath, 1, "distribution 必须是 %s 之一，实际: %r" % (list(VALID_DISTRIBUTION), manifest.get("distribution")))
    compat = manifest.get("compat")
    if not isinstance(compat, list) or not compat:
        err(mpath, 1, "compat 必须是非空数组")
    verified = manifest.get("verified")
    if verified is None:
        err(mpath, 1, "缺少 verified 字段（实测过的 agent；compat 是声称兼容，verified 是真的跑过）")
    elif not isinstance(verified, list):
        err(mpath, 1, "verified 必须是数组")
    else:
        for v in verified:
            if v not in compat:
                err(mpath, 1, "verified 里的 %s 不在 compat 里（声称兼容的集合必须包含实测过的）" % v)
        unknown = [c for c in compat if c not in KNOWN_AGENTS]
        if unknown:
            err(mpath, 1, "compat 里有未登记的 agent: %s" % ", ".join(unknown))
    # 分发模型必须与实际文件一致
    has_pkg = os.path.exists(os.path.join(d, "package.json"))
    dist = manifest.get("distribution")
    if dist == "cli-backed" and not has_pkg:
        err(mpath, 1, "distribution=cli-backed 但目录里没有 package.json")
    if dist == "self-contained" and has_pkg:
        err(mpath, 1, "distribution=self-contained 但目录里有 package.json（会改变安装行为）")

    # 必备文件：CLI 支撑技能只随 npm 包发一个 README；自包含技能中英文都要
    required = ["SKILL.md", "README.md"]
    if manifest.get("distribution") == "self-contained":
        required.append("README.zh-CN.md")
    for req in required:
        if not os.path.exists(os.path.join(d, req)):
            err(d, 1, "缺少必备文件: %s" % req)

    # resources 里列的文件必须存在
    res = manifest.get("resources") or {}
    if isinstance(res, dict):
        for group, items in res.items():
            if not isinstance(items, list):
                continue
            for relpath in items:
                if not os.path.exists(os.path.join(d, relpath)):
                    err(d, 1, "resources.%s 指向的文件不存在: %s" % (group, relpath))
    else:
        err(mpath, 1, "resources 必须是对象（references/assets/scripts → 文件列表）")

    # SKILL.md frontmatter
    skill_md = os.path.join(d, "SKILL.md")
    if os.path.exists(skill_md):
        fm, body_start = parse_frontmatter(read(skill_md))
        if not fm:
            err(skill_md, 1, "缺少 YAML frontmatter")
        else:
            if fm.get("name") != name:
                err(skill_md, 1, "frontmatter.name (%r) 与目录名 (%s) 不一致" % (fm.get("name"), name))
            if not fm.get("description"):
                err(skill_md, 1, "frontmatter.description 为空")
            if len(fm.get("description", "")) > 600:
                warn(skill_md, 1, "frontmatter.description 超过 600 字符，模型每次都会带上它，建议精简")
            # frontmatter 与 manifest 的 description 允许语言不同（见 shared/meta/skill-manifest.schema.md），
            # 只约束长度——这两段话每次都会进上下文。
            mdesc = manifest.get("description") or ""
            if len(mdesc) > 400:
                warn(mpath, 1, "manifest.description 超过 400 字符，建议精简")
        lines = read(skill_md).splitlines()
        if len(lines) > SKILL_MD_MAX_LINES:
            err(skill_md, len(lines), "SKILL.md 共 %d 行，超过 %d 行上限；细节请下沉到 references/"
                % (len(lines), SKILL_MD_MAX_LINES))
        elif len(lines) > 180:
            warn(skill_md, len(lines), "SKILL.md 共 %d 行，建议压到 180 行以内（目标 ≤%d）"
                 % (len(lines), SKILL_MD_MAX_LINES))
        # 必须有「相关资源」之类的索引段，方便模型按需加载；
        # CLI 支撑技能只随包发 SKILL.md 与 manifest.json，没有 references/ 可引
        if manifest.get("distribution") == "self-contained":
            text = read(skill_md)
            if "references/" not in text and "assets/" not in text:
                warn(skill_md, 1, "SKILL.md 没有引用 references/ 或 assets/，可能把手册写在了正文里")
    return manifest


def check_marketplace(skills):
    if not os.path.exists(MARKETPLACE):
        err(MARKETPLACE, 1, "市场清单不存在")
        return
    try:
        mp = json.loads(read(MARKETPLACE))
    except Exception as exc:
        err(MARKETPLACE, 1, "marketplace.json 解析失败: %s" % exc)
        return
    plugins = {p.get("name"): p for p in mp.get("plugins", [])}
    for name, d in skills:
        if name not in plugins:
            err(MARKETPLACE, 1, "marketplace.json 里没有登记技能: %s" % name)
            continue
        p = plugins[name]
        src = p.get("source", "").replace("\\", "/")
        if src != "./skills/%s" % name:
            err(MARKETPLACE, 1, "%s 的 source 应为 ./skills/%s，实际 %r" % (name, name, p.get("source")))
        if not p.get("description"):
            err(MARKETPLACE, 1, "%s 在 marketplace.json 里缺 description" % name)
    for pname in plugins:
        if not os.path.isdir(os.path.join(SKILLS_DIR, pname)):
            err(MARKETPLACE, 1, "marketplace.json 登记了不存在的技能: %s" % pname)


def vtuple(v):
    """把版本号拆成可比较的元组：1.2.3 → (1, 2, 3)。"""
    out = []
    for part in str(v).split("."):
        try:
            out.append(int(part))
        except ValueError:
            out.append(0)
    return tuple(out)


def check_release_state(skills):
    """发布态：仓库版本、已发布版本、根 README 的下载链接必须对得上。

    过去「仓库领先于发布」这件事只藏在链接里——读者点下去拿到的是旧版，
    维护者也看不出来。这里把它变成结构化的一处记录，并强制三处一致。
    """
    path = os.path.join(ROOT, "release-state.json")
    if not os.path.exists(path):
        err(path, 1, "缺少 release-state.json（记录每个技能已发布到哪一版）")
        return
    try:
        state = json.loads(read(path))
    except Exception as exc:
        err(path, 1, "release-state.json 解析失败: %s" % exc)
        return

    readmes = {fn: read(os.path.join(ROOT, fn)) for fn in ROOT_READMES if os.path.exists(os.path.join(ROOT, fn))}

    for name, d in skills:
        if name not in state:
            err(path, 1, "release-state.json 里没有登记技能: %s" % name)
            continue
        entry = state[name] or {}
        published = entry.get("published")
        manifest = json.loads(read(os.path.join(d, "manifest.json")))
        repo_version = manifest.get("version", "")

        if published is None:
            # 没发布过：根 README 的下载位必须还是未替换的标记
            marker = "<!-- download:%s -->" % name
            for fn, text in readmes.items():
                if marker not in text:
                    err(os.path.join(ROOT, fn), 1,
                        "%s 尚未发布，根 README 的下载位应是未替换的标记 %s" % (name, marker))
            continue

        tag = entry.get("tag") or ("%s-v%s" % (name, published))

        if vtuple(published) > vtuple(repo_version):
            err(path, 1, "%s 的已发布版本 %s 高于仓库版本 %s" % (name, published, repo_version))
        elif vtuple(published) == vtuple(repo_version):
            # 版本号相同不代表内容相同——**发布之后又改过**才是真问题。
            # 判据：技能的最近一次改动是不是发布 tag 的祖先；不是，说明发布后动了它。
            if content_changed_after_release(name, tag):
                warn(path, 1, "%s 在 %s 发布之后又改过内容：需要 bump 版本号重新发布"
                     % (name, tag))

        for fn, text in readmes.items():
            if ("releases/download/%s/" % tag) not in text:
                err(os.path.join(ROOT, fn), 1,
                    "%s 的下载链接与 release-state.json 不一致（应指向 tag %s）" % (name, tag))
        # 内部一致还不够：链接背后必须真的有 release。
        # 本仓库踩过这个坑——README 里的下载链接写得很齐，GitHub 上却一个 release 都没有。
        if not check_release_exists(tag):
            err(path, 1, "%s 标为已发布（%s），但 GitHub 上找不到这个 release；链接是死链" % (name, tag))


def content_changed_after_release(skill_name, tag):
    """这个技能在发布 tag 之后又改过吗？

    判据：技能的最近一次提交是不是该 tag 的祖先。是 → 发布时包含了这批改动；否 → 发布后又动了它。
    git 不可用或查不到时返回 False（不因为环境问题误报）。
    """
    if not shutil.which("git"):
        return False
    try:
        tag_commit = subprocess.run(["git", "rev-list", "-n", "1", tag],
                                    capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60).stdout.strip()
        if not tag_commit:
            return False
        skill_commit = subprocess.run(
            ["git", "log", "-1", "--format=%H", "--", "skills/%s" % skill_name],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60).stdout.strip()
        if not skill_commit:
            return False
        if skill_commit == tag_commit:
            return False
        proc = subprocess.run(["git", "merge-base", "--is-ancestor", skill_commit, tag_commit],
                              capture_output=True, timeout=60)
        return proc.returncode != 0
    except Exception:
        return False


def check_release_exists(tag):
    """GitHub 上这个 tag 的 release 真的存在吗？

    用 gh 查；gh 不可用或没网时返回 True（跳过），不因为环境问题误报。
    """
    if not shutil.which("gh"):
        return True
    try:
        proc = subprocess.run(["gh", "release", "view", tag],
                              capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
        return proc.returncode == 0
    except Exception:
        return True


def check_root_readme(skills):
    for fn in ROOT_READMES:
        path = os.path.join(ROOT, fn)
        if not os.path.exists(path):
            err(path, 1, "根 README 缺失")
            continue
        text = read(path)
        for name, d in skills:
            if ("### %s" % name) not in text:
                err(path, 1, "缺少技能区块: ### %s" % name)
            if ("./skills/%s/SKILL.md" % name) not in text:
                err(path, 1, "缺少技能链接: ./skills/%s/SKILL.md" % name)


# ── 通用 Markdown 结构 ────────────────────────────────────────────────────────

FENCE_RE = re.compile(r"^(\s*)(```+|~~~+)(.*)$")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")


def md_files(scope):
    out = []
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in ("dist", "node_modules", ".git", "__pycache__")]
        for fn in files:
            if fn.endswith(".md"):
                out.append(os.path.join(base, fn))
    if scope:
        out = [f for f in out if any(("/%s/" % s) in f.replace("\\", "/") for s in scope)]
    return sorted(out)


def check_markdown(path):
    lines = read(path).splitlines()
    in_fence = False
    fence_marker = ""
    headings = []          # (行号, 级别, 标题)
    anchors = {}           # 标题文本 → 出现次数
    tables = []            # (起始行, 表头列数)
    prev_level = 0
    prev_heading_line = 0
    i = 0
    while i < len(lines):
        line = lines[i]
        m = FENCE_RE.match(line)
        if m:
            marker = m.group(2)
            if not in_fence:
                in_fence = True
                fence_marker = marker[0]
                if not m.group(3).strip():
                    warn(path, i + 1, "代码围栏没有标语言")
            elif marker[0] == fence_marker:
                in_fence = False
                fence_marker = ""
            i += 1
            continue
        if in_fence:
            i += 1
            continue

        h = HEADING_RE.match(line)
        if h:
            level = len(h.group(1))
            title = h.group(2).strip()
            if prev_level and level > prev_level + 1:
                err(path, i + 1, "标题从 h%d 直接跳到 h%d" % (prev_level, level))
            prev_level = level
            headings.append((i + 1, level, title))
            key = re.sub(r"[`*_]", "", title).strip().lower()
            anchors[key] = anchors.get(key, 0) + 1

        # 表格：连续以 | 开头的行，列数应一致
        if line.strip().startswith("|") and line.strip().endswith("|"):
            cols = len([c for c in line.strip().strip("|").split("|")])
            if tables and tables[-1][0] == i:
                tables[-1][2].append((i + 1, cols))
            else:
                tables.append((i, cols, []))
        else:
            if tables and tables[-1][2]:
                _check_table(path, tables.pop())
            tables = []
        i += 1
    if tables and tables[-1][2]:
        _check_table(path, tables.pop())
    if in_fence:
        err(path, len(lines), "代码围栏没有闭合")

    for title, count in anchors.items():
        if count > 1:
            err(path, 1, "标题重复（锚点会冲突）: %s （%d 次）" % (title, count))
    return headings


def _check_table(path, tbl):
    start, head_cols, rows = tbl
    for line_no, cols in rows:
        if cols != head_cols:
            err(path, line_no, "表格列数不一致（表头 %d 列，本行 %d 列）" % (head_cols, cols))
            return


LINK_RE = re.compile(r"\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")


def strip_fenced(text):
    """把代码围栏内、以及行内代码里的内容替换成空行，保持行号不变。"""
    out, in_fence, marker = [], False, ""
    for line in text.splitlines():
        m = FENCE_RE.match(line)
        if m:
            if not in_fence:
                in_fence, marker = True, m.group(2)[0]
            elif m.group(2)[0] == marker:
                in_fence, marker = False, ""
            out.append("")
            continue
        out.append("" if in_fence else re.sub(r"`[^`]*`", lambda m: " " * len(m.group(0)), line))
    return "\n".join(out)


def check_links(path):
    text = strip_fenced(read(path))
    base = os.path.dirname(path)
    for m in LINK_RE.finditer(text):
        target = m.group(1)
        if target.startswith(("http://", "https://", "mailto:")):
            continue
        line = text[: m.start()].count("\n") + 1
        if target.startswith("#"):
            continue                      # 页内锚点由别处保证
        fpath, _, anchor = target.partition("#")
        if not fpath:
            continue
        resolved = os.path.normpath(os.path.join(base, fpath.replace("/", os.sep)))
        if not os.path.exists(resolved):
            err(path, line, "链接指向不存在的文件: %s" % target)


def heading_levels(text):
    """标题的层级序列，用于比对中英文档的结构。"""
    return [(len(m.group(1)), m.group(2).strip())
            for m in re.finditer(r"^(#{1,6})\s+(.+)$", text, re.M)]


def check_readme_parity(skills):
    """中英两份 README 的**结构**必须一致：文字可以不同，骨架不能不同。"""
    en = os.path.join(ROOT, "README.md")
    zh = os.path.join(ROOT, "README.zh-CN.md")
    if os.path.exists(en) and os.path.exists(zh):
        en_skill_sections = re.findall(r"^###\s+(\S+)\s*$", read(en), re.M)
        zh_skill_sections = re.findall(r"^###\s+(\S+)\s*$", read(zh), re.M)
        if en_skill_sections != zh_skill_sections:
            err(zh, 1, "中英根 README 的技能区块顺序不一致：\n  EN: %s\n  ZH: %s"
                % (", ".join(en_skill_sections), ", ".join(zh_skill_sections)))
        # 选择地图的技能顺序
        for fn in ("README.md", "README.zh-CN.md"):
            text = read(os.path.join(ROOT, fn))
            m = re.search(r"^\|\s*`(?:[a-z-]+)`\s*\|.*$", text, re.M)
        en_map = re.findall(r"^\|\s*`([a-z-]+)`\s*\|", read(en), re.M)
        zh_map = re.findall(r"^\|\s*`([a-z-]+)`\s*\|", read(zh), re.M)
        if en_map != zh_map:
            err(zh, 1, "中英根 README 的选择地图内容不一致：\n  EN: %s\n  ZH: %s"
                % (", ".join(en_map), ", ".join(zh_map)))

    for name, d in skills:
        a = os.path.join(d, "README.md")
        b = os.path.join(d, "README.zh-CN.md")
        if not (os.path.exists(a) and os.path.exists(b)):
            continue
        la = [lv for lv, _ in heading_levels(read(a))]
        lb = [lv for lv, _ in heading_levels(read(b))]
        if la != lb:
            err(b, 1, "%s 的中英 README 标题结构不一致：\n  EN: %s\n  ZH: %s" % (name, la, lb))


def check_shared_not_referenced(skills):
    """shared/ 不随技能分发，技能正文里引用它会让用户机器上找不到。"""
    for name, d in skills:
        for base, dirs, files in os.walk(d):
            dirs[:] = [x for x in dirs if not x.startswith(".")]
            for fn in files:
                if not fn.endswith(".md"):
                    continue
                p = os.path.join(base, fn)
                for m in re.finditer(r"shared/[a-z-]+/[a-z-]+\.md", read(p)):
                    err(p, read(p)[: m.start()].count("\n") + 1,
                        "技能正文引用了 shared/ 的文件（它不随技能分发）：%s" % m.group(0))


def check_cross_references(skills):
    """技能之间互相引用时，被引用的技能必须存在。"""
    for name, d in skills:
        for base, dirs, files in os.walk(d):
            dirs[:] = [x for x in dirs if not x.startswith(".")]
            for fn in files:
                if not fn.endswith(".md"):
                    continue
                p = os.path.join(base, fn)
                text = read(p)
                for m in re.finditer(r"`([a-z][a-z0-9-]{2,})`", text):
                    other = m.group(1)
                    if other in ("skills", "scripts", "references", "assets", "dist", "shared"):
                        continue
                    if os.path.isdir(os.path.join(SKILLS_DIR, other)) and other != name:
                        continue
                    if re.search(r"skills/%s/" % re.escape(other), text):
                        continue
                    # 只在明确的"技能"上下文里报错，避免把 `else` / `ufw` 这类代码当成技能名
                    ctx = re.search(r"(?:用|使用|见|参见|改用|换成)\s*`%s`\s*技能|技能\s*`%s`"
                                    % (re.escape(other), re.escape(other)), text)
                    if ctx:
                        if not os.path.isdir(os.path.join(SKILLS_DIR, other)):
                            err(p, text[: m.start()].count("\n") + 1,
                                "引用了不存在的技能: %s" % other)


def main():
    argv = sys.argv[1:]
    # 发布态检查可以单独跳过：发布**之前**它必然不一致（链接还是标记、状态还没更新），
    # 这类错误由发布动作本身解决，不该拦住打包。发布完再跑一次完整校验即可复核。
    skip_release_state = "--skip-release-state" in argv
    args = [a for a in argv if not a.startswith("-")]
    scope = set()
    for a in args:
        scope.add(os.path.basename(a.rstrip("/\\")))

    skills = load_skills(scope)
    if not skills:
        print("没有找到技能目录（skills/*/manifest.json）")
        return 2

    for name, d in skills:
        check_manifest(name, d)
    if not scope:
        check_marketplace(skills)
        check_root_readme(skills)
        if not skip_release_state:
            check_release_state(skills)
        check_readme_parity(skills)
    check_shared_not_referenced(skills)
    for path in md_files(scope):
        check_markdown(path)
        check_links(path)
    check_cross_references(skills)

    for w in warnings:
        print("WARN: " + w)
    for e in errors:
        print("ERROR: " + e)
    print()
    print("检查了 %d 个技能、%d 个 Markdown 文件：%d 错 %d 警" %
          (len(skills), len(md_files(scope)), len(errors), len(warnings)))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
