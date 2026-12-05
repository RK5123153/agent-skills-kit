#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Markdown 学习笔记交付前自检。

用法:
    python check_note.py <文档.md> [更多文档.md ...]
    python check_note.py --all            # 自动发现当前目录下所有 .md

豁免: 行内出现 <!--check:skip--> 跳过该行的行内检查；单独成行则跳过紧随其后的围栏块。

只依赖标准库。退出码: 0 = 无错误（可能有警告）, 1 = 有错误, 2 = 用法错误。
"""

import argparse
import os
import re
import sys

# ---------------------------------------------------------------- 词表

COLLOQUIAL = [
    "大致", "差不多", "基本上", "外加", "搞定", "搞定了", "搞不定", "算了吧",
    "就好了", "就行了", "就对了", "反正", "咱们", "好家伙", "就这么着",
]
# 说明：「不会写回」「看不到（内存可见性）」「拿不到锁」这类固定技术搭配不算口语，
# 因此不进入词表，避免误报。
SECOND_PERSON = ["你", "您"]
REDUNDANT_TAIL = [
    "文档结束", "全文完", "全文结束", "完结撒花", "完结", "the end", "end of document",
]
# 抑制标记：行内出现即跳过该行的行内检查；单独成行则跳过紧随其后的整个围栏块。
SKIP_MARK = "<!--check:skip-->"

MD_INLINE_CODE = re.compile(r"`[^`\n]*`")
CODE_SPAN_RE = re.compile(r"(`+)(.+?)\1")
FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})\s*(\S*)\s*$")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
ANCHOR_RE = re.compile(r'<a\s+id="([^"]+)"\s*>\s*</a>|<a\s+id="([^"]+)"\s*>')
TOC_LINK_RE = re.compile(r"\[([^\]]*)\]\(\s*#([^)\s]+)\s*\)")
IMG_RE = re.compile(r"!\[([^\]]*)\]\(([^)]*)\)")
CN_NUM = "一二三四五六七八九十百"
CH_NUM_RE = re.compile(r"^\s*([" + CN_NUM + r"]+)\s*[.、]?\s*(.*)$")
SEC_NUM_RE = re.compile(r"^\s*(\d+)\.(\d+)(?:\.(\d+))?\s+(.*)$")
WHOLE_BOLD_RE = re.compile(r"^\*\*[^*]+\*\*$")
CODE_SPAN_SPACE_RE = re.compile(r"^`+.+`+$")


def code_spans(line):
    """返回一行中成对代码跨度的内容（正确处理 ``` 与 `` 两种定界）。"""
    return [m.group(2) for m in CODE_SPAN_RE.finditer(line)]
MERMAID_KW = ["participant", "classDef", "graph ", "flowchart "]
RESERVED_PARTICIPANT = {
    "link", "note", "loop", "alt", "end", "par", "opt", "critical", "rect",
    "activate", "deactivate", "autonumber", "box", "break", "alt",
}


def eprint(*a):
    print(*a)


class Issue:
    __slots__ = ("line", "rule", "msg", "level")

    def __init__(self, line, rule, msg, level="error"):
        self.line = line
        self.rule = rule
        self.msg = msg
        self.level = level

    def __str__(self):
        return "%-6s L%-5d %-14s %s" % (self.level.upper(), self.line, self.rule, self.msg)


def split_cells(line):
    """按未转义的 | 切分表格行；反引号内的竖线同样切分（GFM 语义）。"""
    s = re.sub(r"<!--.*?-->", "", line).strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith("\\|"):
        s = s[:-1]
    cells, cur, i = [], [], 0
    while i < len(s):
        ch = s[i]
        if ch == "\\" and i + 1 < len(s):
            cur.append(s[i + 2 - 1])
            i += 2
            continue
        if ch == "|":
            cells.append("".join(cur).strip())
            cur = []
            i += 1
            continue
        cur.append(ch)
        i += 1
    cells.append("".join(cur).strip())
    return cells


def is_delimiter_row(cells):
    if not cells:
        return False
    return all(re.fullmatch(r":?-{1,}:?", c.strip()) for c in cells)


def normalize_title(s):
    """去掉锚点标签、空白、末尾标点，用于比对目录条目与正文标题。"""
    s = re.sub(r"<a\s+id=\"[^\"]+\"\s*>\s*</a>|<a\s+id=\"[^\"]+\"\s*>", "", s)
    s = s.replace("`", "")
    s = re.sub(r"\s+", "", s)
    return s.rstrip(".。、,")


CN_DIGITS = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7,
             "八": 8, "九": 9, "十": 10, "百": 100}


def cn_to_int(s):
    """把「一」「十二」这类中文数字转成整数，无法解析时返回 None。"""
    if not s:
        return None
    if s == "十":
        return 10
    if "十" in s:
        head, _, tail = s.partition("十")
        h = CN_DIGITS.get(head, 1) if head else 1
        t = CN_DIGITS.get(tail, 0) if tail else 0
        return h * 10 + t
    val = 0
    for ch in s:
        if ch not in CN_DIGITS:
            return None
        val = val * 10 + CN_DIGITS[ch]
    return val


def github_slug(text):
    """按 GitHub 规则生成标题锚点：小写、去标点、空格转连字符。"""
    s = re.sub(r"<[^>]+>", "", text)
    s = s.replace("`", "").strip().lower()
    s = re.sub(r"[^\w\s一-鿿-]", "", s, flags=re.UNICODE)
    # GitHub 的 slugger 是「每个空格换一个连字符」，不合并连续空格
    return re.sub(r"\s", "-", s.strip())


def detect_chapter_no(text, ordinal):
    """推断章节号：显式数字前缀优先（1. / Phase 1 / 第一章），否则用出现顺序。"""
    m = re.match(r"^(\d+)\s*[.、]", text)
    if m:
        return int(m.group(1))
    m = re.match(r"^Phase\s+(\d+)", text, re.I)
    if m:
        return int(m.group(1))
    m = re.match(r"^第\s*([一二三四五六七八九十百]+)\s*[章讲部分篇]", text)
    if m:
        v = cn_to_int(m.group(1))
        if v:
            return v
    return ordinal


def strip_inline_code(s):
    return MD_INLINE_CODE.sub("", s)


# ---------------------------------------------------------------- 检查

def check_file(path):
    issues = []
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            raw = f.read()
    except UnicodeDecodeError:
        with open(path, "r", encoding="gbk", errors="replace") as f:
            raw = f.read()
    lines = raw.split("\n")

    # 笔记体判定：显式锚点，或「一、二、三 / 1.」这类编号章标题。
    # 笔记体才适用书面语规则；CLI 说明、README 等其它体裁只做结构性检查。
    note_style = bool(re.search(r'<a\s+id="', raw)) or bool(
        re.search(r"^##\s+(?:[" + CN_NUM + r"]+|\d+)\s*[.、]", raw, re.M))

    in_fence = False
    fence_marker = None
    fence_lang = ""
    fence_start = 0
    skip_fence = False
    pending_skip_block = False
    mermaid_blocks = []
    html_block_tag = None
    html_block_start = 0

    headings = []        # (lineno, level, raw_text, anchor or None)
    slug_sources = []    # (level, 保留空格的标题原文)，用于生成 GitHub 锚点
    anchors = {}         # id -> lineno
    toc_links = []       # (lineno, text, target)
    toc_list_lines = set()   # 列表式目录所在的行号
    chapters = []        # level-2 标题的 (lineno, title)
    chapter_of_sec = {}  # level-3/4 标题 -> 所属章节序号
    sec_headings = []    # (lineno, level, spaced_text, chapter_no, in_appendix)
    sec_context = {}     # lineno -> (chapter_no, in_appendix)

    cur_chapter = 0
    chapter_no = 0
    in_appendix = False
    pending_sec = {}     # (chapter_no, level[, parent]) -> last sec number
    last_sec = {}        # chapter_no -> 最近一个三级标题的 .Y 编号

    for idx, raw_line in enumerate(lines, start=1):
        line = raw_line.rstrip("\r")
        stripped = line.strip()

        # ---- 代码围栏
        m = FENCE_RE.match(line)
        if m:
            marker = m.group(1)[0] * 3
            if not in_fence:
                in_fence = True
                fence_marker = marker
                fence_lang = m.group(2)
                fence_start = idx
                skip_fence = pending_skip_block or (SKIP_MARK in line)
                pending_skip_block = False
                if not skip_fence and fence_lang.lower() == "mermaid":
                    mermaid_blocks.append((idx, []))
                if not skip_fence and not fence_lang:
                    issues.append(Issue(idx, "MD040", "代码围栏未指定语言"))
            elif stripped.startswith(marker):
                in_fence = False
                fence_marker = None
                fence_lang = ""
                skip_fence = False
                if mermaid_blocks and mermaid_blocks[-1][0] == fence_start:
                    mermaid_blocks[-1] = (fence_start, mermaid_blocks[-1][1])
            continue

        if in_fence:
            if not skip_fence and mermaid_blocks and mermaid_blocks[-1][0] == fence_start:
                mermaid_blocks[-1][1].append((idx, line))
            continue

        # ---- 抑制标记
        if stripped == SKIP_MARK:
            pending_skip_block = True
            continue
        skip_inline = SKIP_MARK in line

        # ---- HTML 块内空行（SVG 空白陷阱）
        if html_block_tag:
            if not stripped:
                issues.append(Issue(
                    idx, "HTML-BLANK",
                    "<%s> 块内出现空行：Markdown 的 HTML 块遇空行即结束，"
                    "其后的 SVG 元素会被 <p> 包裹并提前闭合 <svg>，渲染成空白图" % html_block_tag))
                html_block_tag = None
            elif re.search(r"</%s>" % html_block_tag, line):
                html_block_tag = None
            continue

        open_tag = re.match(r"<(figure|style|svg|div)\b", stripped)
        if open_tag:
            html_block_tag = open_tag.group(1)
            html_block_start = idx
            continue

        # ---- 行内规则
        if not skip_inline:
            if "\t" in line:
                issues.append(Issue(idx, "MD010", "行内含硬制表符"))
            if line != line.rstrip():
                issues.append(Issue(idx, "TRAILING", "行尾有多余空白", "warn"))

            if WHOLE_BOLD_RE.match(stripped):
                issues.append(Issue(
                    idx, "MD036",
                    "整行纯加粗会被判为伪标题：改为四级标题或补正文（FAQ 问题行可保留）", "warn"))

            prose = strip_inline_code(line)
            if note_style:
                for w in COLLOQUIAL:
                    if w in prose:
                        issues.append(Issue(idx, "COLLOQUIAL", "口语化措辞「%s」，改为书面语" % w))
                for w in SECOND_PERSON:
                    if w in prose:
                        issues.append(Issue(idx, "SECOND-PERSON", "第二人称「%s」，改为「需/应/必须/建议」" % w))
            if any(c.startswith(" ") and c.endswith(" ") and c.strip() for c in code_spans(line)):
                issues.append(Issue(idx, "MD038", "代码跨度首尾带空格，改写为「左列为 `X`」"))

            for m2 in IMG_RE.finditer(line):
                desc, url = m2.group(1), m2.group(2).strip()
                if not url:
                    issues.append(Issue(idx, "IMG-PLACEHOLDER", "空图片占位符「![%s]」会渲染成破图，删除" % desc))

        # 目录条目识别：列表项行，或一行内有多个页内链接（散文式目录）；
        # 行内单个交叉引用不算目录条目
        line_links = list(TOC_LINK_RE.finditer(line))
        if line_links:
            is_list_item = bool(re.match(r"^\s*[-*+]\s+\[", line))
            if is_list_item or len(line_links) >= 2:
                for m2 in line_links:
                    toc_links.append((idx, m2.group(1), m2.group(2)))
                if is_list_item:
                    toc_list_lines.add(idx)

        # ---- 标题
        mh = HEADING_RE.match(line)
        if mh:
            level = len(mh.group(1))
            text = mh.group(2).strip()
            anchor_ids = [g for g in ANCHOR_RE.findall(text) for g in g if g]
            anchor = anchor_ids[0] if anchor_ids else None
            for aid in anchor_ids:
                if aid in anchors:
                    issues.append(Issue(idx, "DUP-ANCHOR", "锚点 id 重复：%s（首次出现于 L%d）" % (aid, anchors[aid])))
                else:
                    anchors[aid] = idx
            plain = normalize_title(text)
            spaced = re.sub(r"<a\s+id=\"[^\"]+\"\s*>\s*</a>|<a\s+id=\"[^\"]+\"\s*>", "", text).strip()
            headings.append((idx, level, plain, anchor))
            slug_sources.append((level, spaced))

            if level == 2:
                if re.search(r"^(目录|目\s*录|Table of Contents|TOC)$", plain, re.I):
                    pass  # 目录标题不计入章节
                else:
                    cur_chapter += 1
                    chapters.append((idx, plain))
                    in_appendix = bool(re.match(r"^附录", plain))
                    chapter_no = detect_chapter_no(spaced, cur_chapter)
                    sec_context[idx] = (chapter_no, in_appendix)
            elif level in (3, 4):
                chapter_of_sec[idx] = cur_chapter
                sec_context[idx] = (chapter_no, in_appendix)
                sec_headings.append((idx, level, spaced, chapter_no, in_appendix))
            # 标题前后空行
            if idx > 1 and lines[idx - 2].strip() != "":
                issues.append(Issue(idx, "MD022", "标题前缺空行", "warn"))
            if idx < len(lines) and lines[idx].strip() != "":
                issues.append(Issue(idx, "MD022", "标题后缺空行", "warn"))

    if in_fence:
        issues.append(Issue(fence_start, "FENCE", "代码围栏未闭合（起始于 L%d）" % fence_start))

    # ---- 子标题编号（仅当文档采用 X.Y 编号时校验；未采用的文档不强制）
    uses_numbering = any(re.match(r"^\d+\.\d+", s) for (_i, _l, s, _c, _a) in sec_headings)
    if uses_numbering:
        for (idx, level, spaced, chapter_no, in_appendix) in sec_headings:
            ms = SEC_NUM_RE.match(spaced)
            if not ms:
                if not in_appendix:
                    issues.append(Issue(idx, "SEC-NUM", "子标题「%s」缺少 X.Y 编号" % spaced))
                continue
            g1, g2 = int(ms.group(1)), int(ms.group(2))
            g3 = int(ms.group(3)) if ms.group(3) else None
            if g1 != chapter_no:
                issues.append(Issue(
                    idx, "SEC-NUM",
                    "子标题「%s」的首段编号 %d 与所属第 %d 章不符" % (spaced, g1, chapter_no)))
            if level == 3:
                # 三级标题：X.Y，Y 在本章内从 1 连续递增
                key = (chapter_no, 3)
                last = pending_sec.get(key)
                if last is None:
                    if g2 != 1:
                        issues.append(Issue(idx, "SEC-NUM", "子标题「%s」应从 .1 开始" % spaced))
                elif g2 != last + 1:
                    issues.append(Issue(
                        idx, "SEC-NUM",
                        "子标题编号不连续：上一个 .%d，本次 .%d" % (last, g2)))
                pending_sec[key] = g2
                last_sec[chapter_no] = g2
            else:
                # 四级标题：X.Y.Z，Z 在所属小节内从 1 连续递增
                parent = last_sec.get(chapter_no)
                if parent is not None and g2 != parent:
                    issues.append(Issue(
                        idx, "SEC-NUM",
                        "子标题「%s」的第二段编号 %d 与所属小节 .%d 不符" % (spaced, g2, parent)))
                if g3 is None:
                    issues.append(Issue(idx, "SEC-NUM", "四级子标题「%s」应为 X.Y.Z 编号" % spaced))
                else:
                    key = (chapter_no, 4, g2)
                    last = pending_sec.get(key)
                    if last is None:
                        if g3 != 1:
                            issues.append(Issue(idx, "SEC-NUM", "子标题「%s」应从 .1 开始" % spaced))
                    elif g3 != last + 1:
                        issues.append(Issue(
                            idx, "SEC-NUM",
                            "子标题编号不连续：上一个 .%d，本次 .%d" % (last, g3)))
                    pending_sec[key] = g3

    # ---- 重复标题
    seen = {}
    for ln, lv, plain, _a in headings:
        if plain in seen:
            issues.append(Issue(ln, "DUP-HEADING", "标题重复：「%s」（首次出现于 L%d）" % (plain, seen[plain])))
        else:
            seen[plain] = ln

    # ---- 目录与正文标题一一对应
    if toc_links:
        is_toc_title = lambda h: re.search(r"^(目录|目\s*录|Table of Contents|TOC)$", h[2], re.I)
        body_headings = [h for h in headings if h[1] >= 2 and not is_toc_title(h)]
        # 显式锚点 = 本 house style（目录必须列全每个标题）；否则按普通 GitHub Markdown 处理
        house_style = any(h[3] for h in headings)
        if house_style:
            if len(toc_links) != len(body_headings):
                issues.append(Issue(
                    toc_links[0][0], "TOC-COUNT",
                    "目录条目 %d 条 ≠ 正文标题 %d 个" % (len(toc_links), len(body_headings))))
            else:
                for (ln, ttext, _t), (_hl, _lvl, htext, _a) in zip(toc_links, body_headings):
                    if normalize_title(ttext) != htext:
                        issues.append(Issue(
                            ln, "TOC-TEXT",
                            "目录条目「%s」与正文标题「%s」不一致" % (ttext, htext)))
        # 链接解析：先认显式锚点，再认 GitHub 自动生成的标题锚点
        slug_count = {}
        slugs = set()
        for lvl, spaced in slug_sources:
            if lvl < 2:
                continue
            base = github_slug(spaced)
            n = slug_count.get(base, 0)
            slug_count[base] = n + 1
            slugs.add(base if n == 0 else "%s-%d" % (base, n))
        for ln, _t, target in toc_links:
            if target not in anchors and target not in slugs:
                issues.append(Issue(ln, "TOC-LINK", "目录链接 #%s 找不到对应锚点" % target))
        if house_style:
            referenced = set(t for _l, _t, t in toc_links)
            toc_anchors = set(h[3] for h in headings if h[3] and is_toc_title(h))
            for aid, aln in anchors.items():
                if aid not in referenced and aid not in toc_anchors:
                    issues.append(Issue(aln, "TOC-MISSING", "锚点 %s 未出现在目录中" % aid))
            for ln, lvl, plain, anchor in headings:
                if anchor is None and lvl >= 2 and not is_toc_title((ln, lvl, plain, anchor)):
                    issues.append(Issue(
                        ln, "NO-ANCHOR",
                        "标题「%s」缺少显式锚点 <a id=\"sec-...\"></a>" % plain))
        # 目录被标题切开时才需要 MD029 豁免
        toc_lines = set(l for l, _t, _tg in toc_links)
        split_by_heading = bool(toc_list_lines) and any(
            h[0] > min(toc_lines) and h[0] < max(toc_lines) for h in headings)
        if split_by_heading and not re.search(r"markdownlint-disable\s+MD029", raw):
            issues.append(Issue(
                toc_links[0][0], "MD029",
                "目录建议用 <!-- markdownlint-disable MD029 --> 包起来", "warn"))

    # ---- 表格
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.strip().startswith("|"):
            block = []
            j = i
            while j < len(lines) and lines[j].strip().startswith("|"):
                block.append((j + 1, lines[j]))
                j += 1
            if len(block) >= 2:
                hdr_cells = split_cells(block[0][1])
                dlr_cells = split_cells(block[1][1])
                if is_delimiter_row(dlr_cells):
                    if len(dlr_cells) != len(hdr_cells):
                        issues.append(Issue(
                            block[1][0], "GFM-TABLE",
                            "分隔行 %d 列 ≠ 表头 %d 列，整表会退化成竖线文本"
                            % (len(dlr_cells), len(hdr_cells))))
                    for ln, row in block[2:]:
                        rc = split_cells(row)
                        if len(rc) != len(hdr_cells):
                            issues.append(Issue(
                                ln, "GFM-TABLE",
                                "数据行 %d 列 ≠ 表头 %d 列" % (len(rc), len(hdr_cells))))
                else:
                    issues.append(Issue(
                        block[1][0], "GFM-TABLE",
                        "疑似表格但第二行不是分隔行，不会渲染成表格", "warn"))
            i = j
            continue
        i += 1

    # ---- 结尾冗余
    tail = [l.strip() for l in lines[-8:] if l.strip()]
    for t in tail:
        low = t.strip("*#-— 　").lower()
        if any(low == r.strip("*#-— 　").lower() for r in REDUNDANT_TAIL):
            issues.append(Issue(len(lines), "REDUNDANT", "结尾存在装饰性标记「%s」，删除并改为有效结论句" % t))

    # ---- Mermaid
    for start, body in mermaid_blocks:
        text = "\n".join(l for _n, l in body)
        kinds = []
        for ln, l in body:
            for m3 in re.finditer(r"participant\s+([A-Za-z_][A-Za-z0-9_]*)", l):
                if m3.group(1).lower() in RESERVED_PARTICIPANT:
                    issues.append(Issue(ln, "MERMAID-KEYWORD",
                                        "participant 名「%s」是保留字，会导致整图渲染失败" % m3.group(1)))
            for m3 in re.finditer(r"classDef\s+([A-Za-z_][A-Za-z0-9_]*)", l):
                if m3.group(1).lower() in RESERVED_PARTICIPANT:
                    issues.append(Issue(ln, "MERMAID-KEYWORD",
                                        "classDef 名「%s」是保留字" % m3.group(1)))
        if re.search(r"^\s*(graph|flowchart)\b", text, re.M):
            kinds.append("flow")
            if "classDef" not in text:
                issues.append(Issue(start, "MERMAID-COLOR",
                                    "流程图未写 classDef，节点会渲染成白底灰框"))
            if re.search(r"^\s*graph\s+TD\b", text, re.M):
                issues.append(Issue(start, "MERMAID-SIZE",
                                    "graph TD 每层约占 90-100px，改用 graph LR 控制宽高比", "warn"))
        elif re.search(r"^\s*pie\b", text, re.M):
            kinds.append("pie")
            if "%" not in text:
                issues.append(Issue(start, "MERMAID-PIE", "饼图标签建议直接写百分比（如「分类名 30%」）", "warn"))

    return issues


# ---------------------------------------------------------------- 主流程

def discover(folder):
    out = []
    for root, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("node_modules", "skills")]
        for fn in files:
            if fn.endswith(".md"):
                out.append(os.path.join(root, fn))
    return sorted(out)


def main():
    ap = argparse.ArgumentParser(description="Markdown 学习笔记交付前自检")
    ap.add_argument("files", nargs="*", help="待检查的 Markdown 文件")
    ap.add_argument("--all", action="store_true", help="检查当前目录下全部 .md")
    args = ap.parse_args()

    files = list(args.files)
    if args.all or not files:
        files = discover(os.getcwd())
    if not files:
        eprint("没有可检查的文件")
        return 2

    total_err = 0
    total_warn = 0
    for path in files:
        issues = check_file(path)
        errors = [x for x in issues if x.level == "error"]
        warns = [x for x in issues if x.level == "warn"]
        total_err += len(errors)
        total_warn += len(warns)
        eprint("=" * 78)
        eprint("%s  —— 错误 %d，警告 %d" % (path, len(errors), len(warns)))
        eprint("=" * 78)
        if not issues:
            eprint("  通过：未发现问题")
            continue
        for x in sorted(issues, key=lambda y: (y.line, y.level)):
            eprint("  " + str(x))

    eprint("-" * 78)
    eprint("合计：错误 %d，警告 %d" % (total_err, total_warn))
    return 1 if total_err else 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(main())
