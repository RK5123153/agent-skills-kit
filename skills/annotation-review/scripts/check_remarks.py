#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""标注评审报告自检：拦机械错误。

为什么需要
----------
标注式评审最常见的失分点不是判断错，而是**结论与证据对不上**：标签贴反了胜负方、
整体与分维度全部相反、备注只有"更专业"这类空话、不同维度复制同一句、
非平局却两边写一样的理由。这些错误人眼容易漏，机器一查就准。

本脚本解析评审报告（结构见 assets/review-template.md）并逐条检查，只读不改。

用法
----
    python scripts/check_remarks.py <评审报告.md> [更多报告...]
    python scripts/check_remarks.py --selftest        # 跑内置的正例与反例

退出码：0 = 没有 ERROR；非 0 = 有 ERROR。
输出：  ERROR: <文件>:<行号>: <说明>
        WARN:  <文件>:<行号>: <说明>

脚本只查形式。事实对不对、维度归类对不对、备注是不是抄的题目——它查不出来，
必须人工看（见 references/pitfalls.md 第六节）。
"""

import os
import re
import sys
from collections import namedtuple
from difflib import SequenceMatcher

Finding = namedtuple("Finding", "level line code msg")


class Row(object):
    """评审表里的一行：某个模型在某个维度上的结论、标签与备注。"""

    __slots__ = ("side", "verdict", "neg", "pos", "remark", "line")

    def __init__(self, side, verdict, neg, pos, remark, line):
        self.side = side
        self.verdict = verdict
        self.neg = neg
        self.pos = pos
        self.remark = remark
        self.line = line


class Dim(object):
    """一个维度：解析过程中要往里填行，所以是可变对象。"""

    __slots__ = ("key", "title", "line", "rows", "header")

    def __init__(self, key, title, line):
        self.key = key
        self.title = title
        self.line = line
        self.rows = {}
        self.header = None


class Question(object):
    """一道题：七个维度的集合。"""

    __slots__ = ("name", "line", "dims")

    def __init__(self, name, line):
        self.name = name
        self.line = line
        self.dims = {}

DIMS = ["D0", "D1", "D2", "D3", "D4", "D5", "D6"]
VERDICTS = ("更好", "更差", "平局", "跳过")
COLUMNS = ("模型", "结论", "负向标签", "正向标签", "备注")

Q_RE = re.compile(r"^##\s+(Q\d+)\b\s*(.*)$")
D_RE = re.compile(r"^###\s+(D[0-6])\b\s*(.*)$")
ROW_RE = re.compile(r"^\s*\|(.+)\|\s*$")
SEP_RE = re.compile(r"^\s*\|[\s:|-]+\|\s*$")
FENCE_RE = re.compile(r"^\s*(```+|~~~+)")
PLACEHOLDER_RE = re.compile(r"^<[^>]*>$")
EMPTY_REMARKS = ("", "-", "—", "无", "N/A", "n/a")
LABEL_SPLIT_RE = re.compile(r"[;；]")
SPECIFIC_RE = re.compile(r"[0-9０-９“”\"'「」《》]")

# 空话词：命中且没有具体指向（数字、引号、足够长度）就报警告
BUZZWORDS = (
    "更清晰", "更专业", "更规范", "更完整", "更准确", "更简洁", "更美观",
    "核对无误", "没有明显问题", "整体不错", "较为清晰", "比较专业",
    "很好", "不错", "优秀", "无误", "清晰", "专业", "准确",
)

# 备注里用符号/章节号指代位置：普通读者不会用这种方式回查原文
SECTION_REF_RE = re.compile(r"§\s*\d|第\s*\d+\s*[节部分章]|Chapter\s+\d", re.IGNORECASE)

# 标签字段混进备注：整段复制时标签会跟着串到别处
LABEL_MIX_RE = re.compile(r"标签\s*[:：]")

# 备注里用代词称呼两边，或自述核对过程（"我拿原文逐条对过"）：两边一律称"左边""右边"。
# "其他""其它""自我""利他"这类词不是代词，前面那个字命中时不算。
PRONOUN_RE = re.compile(r"(?<![其自利排唯本忘无小大])他|(?<![其])它|你|(?<![自本唯忘无小大])我|她")

# 平台只提供负向标签的维度：好作品靠备注说明，标签栏留空
NO_POSITIVE_LABEL_DIMS = {"D1"}

# 不同维度的备注高度雷同的阈值
NEAR_DUP_RATIO = 0.88

# ── 解析 ──────────────────────────────────────────────────────────────────────

def split_cells(line):
    body = line.strip()
    if body.startswith("|"):
        body = body[1:]
    if body.endswith("|"):
        body = body[:-1]
    return [c.strip() for c in body.split("|")]


def split_labels(text):
    text = text.strip()
    if text in EMPTY_REMARKS:
        return []
    return [t.strip() for t in LABEL_SPLIT_RE.split(text) if t.strip()]


def clean_remark(text):
    text = text.strip()
    if text in EMPTY_REMARKS or PLACEHOLDER_RE.match(text):
        return ""
    return text


def normalize(text):
    """比较用的归一化：去掉所有空白并转小写。"""
    return re.sub(r"\s+", "", text).lower()


def column_index(header):
    if not header:
        return {name: i for i, name in enumerate(COLUMNS)}
    return {name: header.index(name) for name in COLUMNS if name in header}


def parse(text):
    """返回 (questions, issues)。issues 是解析阶段就发现的结构问题。"""
    questions = []
    issues = []
    cur_q = None
    cur_d = None
    in_fence = False
    for i, raw in enumerate(text.splitlines(), start=1):
        if FENCE_RE.match(raw):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = Q_RE.match(raw)
        if m:
            cur_q = Question((m.group(1) + " " + m.group(2)).strip(), i)
            questions.append(cur_q)
            cur_d = None
            continue
        m = D_RE.match(raw)
        if m:
            if cur_q is None:
                cur_q = Question("（未分题）", i)
                questions.append(cur_q)
            key = m.group(1)
            if key in cur_q.dims:
                issues.append(Finding("ERROR", i, "DUPLICATE_DIM",
                                      "%s 里 %s 出现了两次" % (cur_q.name, key)))
            cur_d = Dim(key, m.group(2).strip(), i)
            cur_q.dims[key] = cur_d
            continue
        if cur_d is None or not ROW_RE.match(raw) or SEP_RE.match(raw):
            continue
        cells = split_cells(raw)
        if not cells:
            continue
        if cells[0] in COLUMNS:
            cur_d.header = cells
            missing = [c for c in COLUMNS if c not in cells]
            if missing:
                issues.append(Finding("ERROR", i, "BAD_HEADER",
                                      "%s %s 的表头缺列：%s" % (cur_q.name, cur_d.key, "、".join(missing))))
            continue
        if cells[0] not in ("A", "B"):
            continue
        idx = column_index(cur_d.header)

        def cell(name, default):
            j = idx.get(name, default)
            return cells[j] if j < len(cells) else ""

        cur_d.rows[cells[0]] = Row(
            side=cells[0],
            verdict=cell("结论", 1).strip(),
            neg=split_labels(cell("负向标签", 2)),
            pos=split_labels(cell("正向标签", 3)),
            remark=clean_remark(cell("备注", 4)),
            line=i,
        )
    return questions, issues


# ── 检查 ──────────────────────────────────────────────────────────────────────

def check_remark_text(where, remark, line, out):
    if len(remark) < 4 or re.fullmatch(r"[A-Za-z/、,，\s]+", remark):
        out.append(Finding("ERROR", line, "NO_EVIDENCE_TEXT",
                           "%s 的备注 %r 没有依据（只填了字母或太短）" % (where, remark)))
        return
    if len(remark) < 10:
        out.append(Finding("WARN", line, "TOO_THIN",
                           "%s 的备注只有 %d 个字，多半没写到 L2" % (where, len(remark))))
    if any(b in remark for b in BUZZWORDS) and not SPECIFIC_RE.search(remark) and len(remark) < 30:
        out.append(Finding("WARN", line, "VAGUE",
                           "%s 的备注 %r 是空话，没有具体指向（哪一处、怎么影响使用）" % (where, remark)))
    m = SECTION_REF_RE.search(remark)
    if m:
        out.append(Finding("WARN", line, "SECTION_REF",
                           "%s 的备注用 %s 指代位置，读者定位不到，改成'图 2 的图注''正文讲反馈那段'" % (where, m.group(0))))
    if LABEL_MIX_RE.search(remark):
        out.append(Finding("WARN", line, "LABEL_IN_REMARK",
                           "%s 的备注里混进了标签字段，标签要单独列一行" % where))
    m = PRONOUN_RE.search(remark)
    if m:
        out.append(Finding("ERROR", line, "PRONOUN_IN_REMARK",
                           "%s 的备注里出现了代词「%s」：两边一律称'左边''右边'，"
                           "不写你/我/他/她/它，也不写'我拿原文逐条对过'这类核对过程"
                           % (where, m.group(0))))


def check_dim(q, d, out):
    for side in ("A", "B"):
        if side not in d.rows:
            out.append(Finding("ERROR", d.line, "MISSING_ROW",
                               "%s %s 缺少 %s 行" % (q.name, d.key, side)))
    if "A" not in d.rows or "B" not in d.rows:
        return
    a, b = d.rows["A"], d.rows["B"]

    for r in (a, b):
        if r.verdict not in VERDICTS:
            out.append(Finding("ERROR", r.line, "BAD_VERDICT",
                               "%s %s %s 的结论 %r 不合法，只能是 更好/更差/平局/跳过"
                               % (q.name, d.key, r.side, r.verdict)))
    if a.verdict in VERDICTS and b.verdict in VERDICTS:
        if {a.verdict, b.verdict} == {"更好", "更差"}:
            state = "decided"
        elif a.verdict == b.verdict == "平局":
            state = "tie"
        elif a.verdict == b.verdict == "跳过":
            state = "skip"
        else:
            state = "bad"
    else:
        state = "bad"

    if state == "bad":
        if a.verdict in VERDICTS and b.verdict in VERDICTS:
            out.append(Finding("ERROR", d.line, "VERDICT_PAIR",
                               "%s %s 结论不自洽：A=%s、B=%s（只能是 更好+更差 / 平局+平局 / 跳过+跳过）"
                               % (q.name, d.key, a.verdict, b.verdict)))
        return

    if d.key == "D0" and state == "skip":
        out.append(Finding("ERROR", d.line, "D0_REQUIRED",
                           "%s 的 D0 综合满意度是必填维度，不能跳过" % q.name))

    # 勾了标签就必须写备注
    for r in (a, b):
        if (r.neg or r.pos) and not r.remark:
            out.append(Finding("ERROR", r.line, "LABEL_NO_REMARK",
                               "%s %s %s 勾了标签却没写备注" % (q.name, d.key, r.side)))

    if state == "decided":
        winner = a if a.verdict == "更好" else b
        loser = b if winner is a else a
        if winner.neg:
            out.append(Finding("ERROR", winner.line, "WINNER_NEGATIVE",
                               "%s %s 判 %s 更好，却给它挂了负向标签 %s（标签与结论相反）"
                               % (q.name, d.key, winner.side, "；".join(winner.neg))))
        if loser.pos:
            out.append(Finding("ERROR", loser.line, "LOSER_POSITIVE",
                               "%s %s 判 %s 更差，却给它挂了正向标签 %s（败方不挂 GOOD）"
                               % (q.name, d.key, loser.side, "；".join(loser.pos))))
        if not any((r.neg or r.pos) and r.remark for r in (a, b)):
            if (d.key in NO_POSITIVE_LABEL_DIMS and a.remark and b.remark
                    and normalize(a.remark) != normalize(b.remark)):
                out.append(Finding("WARN", d.line, "NO_POSITIVE_LABEL",
                                   "%s %s 双方都没踩负向表现，而该维度平台只有负向标签：标签栏留空，靠备注写清差异（或改判平局）"
                                   % (q.name, d.key)))
            else:
                out.append(Finding("ERROR", d.line, "NO_EVIDENCE",
                                   "%s %s 非平局，至少一个模型要挂标签并写备注" % (q.name, d.key)))
    elif state == "tie":
        for r in (a, b):
            if not r.remark:
                out.append(Finding("ERROR", r.line, "TIE_NEEDS_REMARK",
                                   "%s %s 判平局，%s 也要写备注" % (q.name, d.key, r.side)))
        if d.key in NO_POSITIVE_LABEL_DIMS and not any(r.neg or r.pos for r in (a, b)):
            # 平台这一维只有负向标签，双方都没踩负向表现：标签栏只能留空
            if a.remark and b.remark:
                out.append(Finding("WARN", d.line, "NO_POSITIVE_LABEL",
                                   "%s %s 判平局，但该维度平台只有负向标签、双方都没踩负向表现：标签栏留空，靠备注写清各自做法"
                                   % (q.name, d.key)))
        else:
            for r in (a, b):
                if not (r.neg or r.pos):
                    out.append(Finding("ERROR", r.line, "TIE_NEEDS_LABELS",
                                       "%s %s 判平局，%s 也要挂标签" % (q.name, d.key, r.side)))
    else:  # skip
        for r in (a, b):
            if r.neg or r.pos:
                out.append(Finding("WARN", r.line, "SKIP_WITH_LABELS",
                                   "%s %s 已跳过，%s 却挂了标签" % (q.name, d.key, r.side)))
            if not r.remark:
                out.append(Finding("WARN", r.line, "SKIP_NO_REASON",
                                   "%s %s 跳过时没写原因" % (q.name, d.key)))

    for r in (a, b):
        if r.remark:
            check_remark_text("%s %s %s" % (q.name, d.key, r.side), r.remark, r.line, out)

    if state in ("decided", "tie") and a.remark and b.remark \
            and normalize(a.remark) == normalize(b.remark):
        out.append(Finding("ERROR", b.line, "SAME_REMARK_BOTH_SIDES",
                           "%s %s 两个模型的备注一字不差（平局也要写清各自的表现）" % (q.name, d.key)))


def check_consistency(q, out):
    d0 = q.dims.get("D0")
    if not d0 or "A" not in d0.rows or "B" not in d0.rows:
        return
    a, b = d0.rows["A"], d0.rows["B"]
    d0_winner = None
    if {a.verdict, b.verdict} == {"更好", "更差"}:
        d0_winner = "A" if a.verdict == "更好" else "B"

    judged = []
    for key in DIMS[1:]:
        d = q.dims.get(key)
        if not d or "A" not in d.rows or "B" not in d.rows:
            continue
        ra, rb = d.rows["A"], d.rows["B"]
        if {ra.verdict, rb.verdict} == {"更好", "更差"}:
            judged.append((key, "A" if ra.verdict == "更好" else "B"))

    if d0_winner and judged and all(w != d0_winner for _, w in judged):
        out.append(Finding("ERROR", d0.line, "ALL_OPPOSITE",
                           "%s 整体判断 %s 更好，但 %d 个有结论的维度全部判 %s 更好"
                           % (q.name, d0_winner, len(judged), judged[0][1])))
    if not judged:
        out.append(Finding("WARN", d0.line, "NO_DIFFERENCE",
                           "%s 六个维度全是平局或跳过，整题没有分出高下" % q.name))


def iter_rows(q):
    for key in DIMS:
        d = q.dims.get(key)
        if not d:
            continue
        for side in ("A", "B"):
            r = d.rows.get(side)
            if r is not None:
                yield key, side, r


def check_copy_in_question(q, out):
    seen = {}
    for key, side, r in iter_rows(q):
        if not r.remark:
            continue
        norm = normalize(r.remark)
        if len(norm) < 4:
            continue
        if norm in seen and seen[norm][0] != key:
            out.append(Finding("ERROR", r.line, "COPY_ACROSS_DIMS",
                               "%s %s %s 的备注与 %s 完全相同（不同维度要写各自的对应表现）"
                               % (q.name, key, side, seen[norm][0])))
        else:
            seen.setdefault(norm, (key, r.line))


def check_near_dup(q, out):
    """不同维度的备注几乎一样：只换几个词的复制粘贴，肉眼容易漏。"""
    rows = [(key, side, r) for key, side, r in iter_rows(q) if r.remark]
    for i in range(len(rows)):
        for j in range(i + 1, len(rows)):
            k1, s1, r1 = rows[i]
            k2, s2, r2 = rows[j]
            if k1 == k2:
                continue
            a, b = normalize(r1.remark), normalize(r2.remark)
            if len(a) < 20 or len(b) < 20:
                continue
            ratio = SequenceMatcher(None, a, b).ratio()
            if ratio >= NEAR_DUP_RATIO:
                out.append(Finding("WARN", r2.line, "REMARK_NEAR_DUP",
                                   "%s %s %s 的备注与 %s %s 几乎一样（相似度 %.2f），不同维度要写各自的对应表现"
                                   % (q.name, k2, s2, k1, s1, ratio)))


def check_batch(questions, out):
    remarks = []
    for q in questions:
        for key, side, r in iter_rows(q):
            if r.remark:
                remarks.append((q.name, key, side, normalize(r.remark), r.line))

    total = len(remarks)
    uniq = len({r[3] for r in remarks})
    if total >= 10 and uniq / total < 0.5:
        out.append(Finding("WARN", remarks[0][4], "REMARK_DUP_RATE",
                           "全部 %d 条备注里只有 %d 种不同写法，重复率过高" % (total, uniq)))

    first = {}
    for qname, key, side, norm, line in remarks:
        if len(norm) < 8:
            continue
        if norm in first and first[norm][0] != qname:
            out.append(Finding("ERROR", line, "COPY_ACROSS_QUESTIONS",
                               "%s %s %s 的备注与 %s 完全相同（跨题复制）"
                               % (qname, key, side, first[norm][0])))
        else:
            first.setdefault(norm, (qname, line))

    if len(questions) >= 5:
        for key in DIMS:
            n = ties = 0
            for q in questions:
                d = q.dims.get(key)
                if not d or "A" not in d.rows:
                    continue
                n += 1
                if d.rows["A"].verdict == "平局":
                    ties += 1
            if n >= 5 and ties / n >= 0.8:
                out.append(Finding("WARN", questions[0].line, "MOSTLY_TIE",
                                   "%s 在 %d 题里有 %d 题判平局；全选「都好」对模型改进没有意义"
                                   % (key, n, ties)))


def check(text):
    """对一份报告做全部检查，返回 findings。"""
    questions, issues = parse(text)
    out = list(issues)
    for q in questions:
        for key in DIMS:
            if key not in q.dims:
                out.append(Finding("ERROR", q.line, "MISSING_DIM",
                                   "%s 缺少维度 %s（七个维度都要有判断，不适用就显式跳过）"
                                   % (q.name, key)))
        for key in DIMS:
            d = q.dims.get(key)
            if d is not None:
                check_dim(q, d, out)
        check_consistency(q, out)
        check_copy_in_question(q, out)
        check_near_dup(q, out)
    check_batch(questions, out)
    out.sort(key=lambda f: (f.line, f.level != "ERROR"))
    return questions, out


# ── 自检 ──────────────────────────────────────────────────────────────────────

CLEAN = """# 标注评审报告

## Q1 库存周转分析

### D0 综合满意度

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更好 | | | 按 SKU 给出周转天数与补货优先级，采购可以直接照着做 |
| B | 更差 | 结论建议价值不佳 | | 只汇总了库存金额，没有补货建议，采购看完还得自己排 |

### D1 指令理解与遵循

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更好 | | | 题目要求的按仓库拆分也做了，四个仓各一张表 |
| B | 更差 | 明确要求遗漏 | | 只有全国汇总，缺题目点名要的按仓库拆分 |

### D2 材料忠实与事实错误

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 平局 | 关键材料遗漏 | | 没用上材料里的退货率列 |
| B | 平局 | 关键材料遗漏 | | 没用上材料里的促销标记列 |

### D3 计算与逻辑

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更好 | | | 周转天数用日均销量口径，与表头写的一致 |
| B | 更差 | 数据计算错误 | | 周转天数用期末库存除以月销量，量纲不对 |

### D4 专业与价值

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更好 | | 落地实用亮点 | 给了 20 个 SKU 的优先级和本周调拨安排 |
| B | 更差 | 证据不足/过度断言 | | 断言库存积压严重，但没给任何数据支撑 |

### D5 信息呈现

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更好 | | 呈现清晰亮点 | 四张表按仓库分列，表头统一，重点行加粗 |
| B | 更差 | 信息组织呈现不佳 | | 金额与周转天数混在同一列，读者得自己拆 |

### D6 视觉美感

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 跳过 | | | 题目是纯数据表，没有版式设计空间 |
| B | 跳过 | | | 题目是纯数据表，没有版式设计空间 |
"""

DIRTY = """# 标注评审报告

## Q1 差评样例

### D0 综合满意度

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更好 | 结论建议价值不佳 | | 更专业 |
| B | 更差 | | 专业权威亮点 | A |

### D1 指令理解与遵循

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更差 | | | 同一句备注 |
| B | 更好 | | | 同一句备注 |

### D2 材料忠实与事实错误

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更差 | | | 同一句备注 |
| B | 更好 | | | 另一句备注 |

### D3 计算与逻辑

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更差 | | | 无 |
| B | 更好 | | | 另一句备注 |

### D4 专业与价值

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更差 | | | 核对无误 |
| B | 更好 | | | 另一句备注 |

### D5 信息呈现

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更差 | | | 另一句备注 |
| B | 更好 | | | 另一句备注 |

### D6 视觉美感

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更差 | | | 另一句备注，我拿原文逐条对过 |
| B | 更好 | | | 另一句备注 |
"""

EXPECTED_IN_DIRTY = {
    "WINNER_NEGATIVE", "LOSER_POSITIVE", "NO_EVIDENCE_TEXT", "NO_EVIDENCE",
    "SAME_REMARK_BOTH_SIDES", "COPY_ACROSS_DIMS", "VAGUE", "ALL_OPPOSITE",
    "REMARK_DUP_RATE", "PRONOUN_IN_REMARK",
}

# 第二组反例：AI 味与平台只有负向标签的维度
DIRTY2 = """# 标注评审报告

## Q1 新规则反例

### D0 综合满意度

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更好 | | | §6.4 写得比另一边细 |
| B | 更差 | 结论建议价值不佳 | | 标签：结论建议价值不佳，§3.2 只给了结论没给依据 |

### D1 指令理解与遵循

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更好 | | | 题目要求的按仓库拆分也做了，四个仓各一张表 |
| B | 更差 | | | 四个仓的表也都有，只是表头写法不一样 |

### D2 材料忠实与事实错误

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更好 | | | 材料里的退货率列用上了，结论里也引用了 3.2% 这个具体数字 |
| B | 更差 | 关键材料遗漏 | | 退货率那一列没用上，结论里也没提 |

### D3 计算与逻辑

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更好 | | | 材料里的退货率列用上了，结论里也引用了 3.2% 这个具体数字，多一句 |
| B | 更差 | 数据计算错误 | | 周转天数用期末库存除以月销量，量纲不对 |

### D4 专业与价值

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更好 | | 落地实用亮点 | 给了 20 个 SKU 的优先级和本周调拨安排 |
| B | 更差 | 证据不足/过度断言 | | 断言库存积压严重，但没给任何数据支撑 |

### D5 信息呈现

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更好 | | 呈现清晰亮点 | 四张表按仓库分列，表头统一，重点行加粗 |
| B | 更差 | 信息组织呈现不佳 | | 金额与周转天数混在同一列，读者得自己拆 |

### D6 视觉美感

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 跳过 | | | 题目是纯数据表，没有版式设计空间 |
| B | 跳过 | | | 题目是纯数据表，没有版式设计空间 |
"""

EXPECTED_IN_DIRTY2 = {
    "SECTION_REF", "LABEL_IN_REMARK", "REMARK_NEAR_DUP", "NO_POSITIVE_LABEL",
}


def selftest():
    _qs, clean = check(CLEAN)
    clean_errors = [f for f in clean if f.level == "ERROR"]
    clean_warns = [f for f in clean if f.level == "WARN"]
    _qs, dirty = check(DIRTY)
    codes = {f.code for f in dirty}
    missing = sorted(EXPECTED_IN_DIRTY - codes)
    _qs2, dirty2 = check(DIRTY2)
    codes2 = {f.code for f in dirty2}
    missing2 = sorted(EXPECTED_IN_DIRTY2 - codes2)
    dirty2_errors = [f for f in dirty2 if f.level == "ERROR"]

    ok = True
    if clean_errors:
        ok = False
        print("自检失败：正例不应有 ERROR，实际：")
        for f in clean_errors:
            print("  %s: %s" % (f.code, f.msg))
    if clean_warns:
        ok = False
        print("自检失败：正例不应有 WARN，实际：")
        for f in clean_warns:
            print("  %s: %s" % (f.code, f.msg))
    if missing:
        ok = False
        print("自检失败：反例应命中这些错误码却没命中：%s" % ", ".join(missing))
    if missing2:
        ok = False
        print("自检失败：新规则反例应命中这些错误码却没命中：%s" % ", ".join(missing2))
    if dirty2_errors:
        ok = False
        print("自检失败：新规则反例只该出 WARN，不该有 ERROR：")
        for f in dirty2_errors:
            print("  %s: %s" % (f.code, f.msg))

    if ok:
        print("自检通过：正例 0 错 0 警；反例命中 %d 类错误（%s）；新规则反例命中 %d 类（%s）"
              % (len(codes), ", ".join(sorted(codes)),
                 len(codes2), ", ".join(sorted(codes2))))
    return 0 if ok else 1


# ── 入口 ──────────────────────────────────────────────────────────────────────

def main(argv):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    if "--selftest" in argv:
        return selftest()

    paths = [a for a in argv if not a.startswith("-")]
    if not paths:
        print(__doc__.strip())
        return 2

    total_err = total_warn = total_q = total_d = 0
    for path in paths:
        if not os.path.exists(path):
            print("ERROR: %s:0: 文件不存在" % path)
            total_err += 1
            continue
        with open(path, encoding="utf-8-sig") as fh:
            text = fh.read()
        questions, findings = check(text)
        for f in findings:
            print("%s: %s:%d: %s" % (f.level, path, f.line, f.msg))
        errs = sum(1 for f in findings if f.level == "ERROR")
        warns = len(findings) - errs
        total_err += errs
        total_warn += warns
        total_q += len(questions)
        total_d += sum(len(q.dims) for q in questions)
        print("%s：%d 题、%d 个维度，%d 错 %d 警" % (path, len(questions),
                                                 sum(len(q.dims) for q in questions), errs, warns))

    print("合计检查 %d 题、%d 个维度：%d 错 %d 警" % (total_q, total_d, total_err, total_warn))
    if total_err:
        print("有 ERROR：先修完再交付。WARN 逐条说明原因。")
    return 1 if total_err else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
