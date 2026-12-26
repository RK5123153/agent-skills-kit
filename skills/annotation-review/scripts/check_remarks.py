#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""标注评审报告自检：拦机械错误。

为什么需要
----------
标注式评审最常见的失分点不是判断错，而是**结论与证据对不上**：标签贴反了胜负方、
整体与分维度全部相反、备注只有"更专业"这类空话、不同维度复制同一句、
非平局却两边写一样的理由。这些错误人眼容易漏，机器一查就准。

本脚本解析评审报告（结构见 assets/review-template.md）并逐条检查，只读不改。
也支持直接校验答题卡 JSON（见 assets/card-example.json）。

两条新规则（1.4.6 起）：
- 非结论选项预算：一张卡七个维度里，都好／都坏／跳过合计最多 NON_CONCLUSIVE_LIMIT 个，超了报错；
- 单选与负向标签解耦：只有负向标签的维度（D1–D3）判了一边好、两边都不挂标签是合法的，
  有正向标签的维度（D4–D6）仍然要求至少一方挂标签。

用法
----
    python scripts/check_remarks.py <评审报告.md> [更多报告...]
    python scripts/check_remarks.py --card <card.json> [更多...]
    python scripts/check_remarks.py --selftest        # 跑内置的正例与反例

退出码：0 = 没有 ERROR；非 0 = 有 ERROR。
输出：  ERROR: <文件>:<行号>: <说明>
        WARN:  <文件>:<行号>: <说明>

脚本只查形式。事实对不对、维度归类对不对、备注是不是抄的题目——它查不出来，
必须人工看（见 references/pitfalls.md 第六节）。
"""

import json
import os
import re
import sys
from collections import namedtuple
from difflib import SequenceMatcher

Finding = namedtuple("Finding", "level line code msg")


class Row(object):
    """评审表里的一行：某个模型在某个维度上的结论、标签与备注。

    side 是内部键（报告模式 A/B，答题卡模式也统一用 A/B：左边=A、右边=B）；
    disp 是给人看的称呼（报告模式 "A"/"B"，答题卡模式 "左模型"/"右模型"）。
    """

    __slots__ = ("side", "verdict", "neg", "pos", "remark", "line", "disp")

    def __init__(self, side, verdict, neg, pos, remark, line, disp=None):
        self.side = side
        self.verdict = verdict
        self.neg = neg
        self.pos = pos
        self.remark = remark
        self.line = line
        self.disp = disp if disp is not None else side


class Dim(object):
    """一个维度：解析过程中要往里填行，所以是可变对象。

    两种形态：
    - 常规：D1–D6，两行（模型 A / 模型 B），各带结论、标签、备注。
    - 单选：D0 综合满意度，一行「单选 + 总备注」，没有标签（见 assets/review-template.md）。

    disp 是这一维在报错里怎么称呼：报告模式用 D1 这种编号，答题卡模式用平台维度名。
    only_neg 表示"这一维平台只有负向标签"：
    - 报告模式没有 options，用常量 NO_POSITIVE_LABEL_DIMS 推断；
    - 答题卡模式从该维的 options 推断（没有正向标签就是只有负向）。
    """

    __slots__ = ("key", "title", "line", "rows", "header", "single", "sverdict",
                 "sremark", "only_neg", "disp")

    def __init__(self, key, title, line, disp=None):
        self.key = key
        self.title = title
        self.line = line
        self.rows = {}
        self.header = None
        self.single = False
        self.sverdict = None
        self.sremark = ""
        self.only_neg = None
        self.disp = disp if disp is not None else key


class Question(object):
    """一道题：七个维度的集合。

    mode 决定报错里的称呼：report 用「Q1 标题 D1 A」，card 用「标题 维度名 左模型」。
    sides 是两边的显示名，报告模式是 A/B，答题卡模式是左模型/右模型。
    """

    __slots__ = ("name", "line", "dims", "mode", "sides")

    def __init__(self, name, line, mode="report", sides=None):
        self.name = name
        self.line = line
        self.dims = {}
        self.mode = mode
        self.sides = sides if sides is not None else {"A": "A", "B": "B"}

    def side_name(self, side):
        return self.sides.get(side, side)

DIMS = ["D0", "D1", "D2", "D3", "D4", "D5", "D6"]
VERDICTS = ("更好", "更差", "平局", "跳过")
SINGLE_VERDICTS = ("左边好", "右边好", "都好", "都坏", "跳过")
CARD_CHOICES = ("左边好", "右边好", "都好", "都坏", "跳过")
CARD_TIES = ("都好", "都坏")
COLUMNS = ("模型", "结论", "负向标签", "正向标签", "备注")

# 非结论选项（都好／都坏／跳过）的上限：一张卡七个维度里合计最多 1 个。
# 平局是最后手段——"都好"占比过高会被系统判成审阅者偷懒（见 references/judgment.md 3.4）。
# 报告模式与答题卡模式共用这一个上限。
NON_CONCLUSIVE_LIMIT = 1

# 硬维度：这三个维度错了，使用者的结论就会跟着错（见 references/judgment.md）
HARD_DIMS = ("D1", "D2", "D3")

# 答题卡的维度顺序：用来认出哪个是综合满意度、哪个是硬维度
CARD_DIM_ORDER = ("综合满意度", "指令理解与遵循", "材料忠实与事实错误",
                  "计算与逻辑", "专业与价值", "信息呈现", "视觉美感")
CARD_HARD_DIMS = ("指令理解与遵循", "材料忠实与事实错误", "计算与逻辑")

# 平台维度名 → 报告里的维度键。答题卡模式按平台原文认维度，
# 认出来之后跟报告模式走同一套规则（见 references/platform-workflow.md 第六节）。
CARD_DIM_KEYS = {
    "综合满意度": "D0",
    "指令理解与遵循": "D1",
    "材料忠实与事实错误": "D2",
    "计算与逻辑": "D3",
    "专业与价值": "D4",
    "信息呈现": "D5",
    "视觉美感": "D6",
}

# 平台标签名里带「正向」的是正向标签，其余是负向标签。
# D1–D3 的标签没有后缀（只有负向标签），D4–D6 带「·负向」「·正向」。
POSITIVE_TAG_MARK = "正向"

# 报告与答题卡都用 D1/D2/D3 认硬维度
ALL_HARD_DIMS = frozenset(HARD_DIMS)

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
    "更全面", "更有条理", "更严谨", "更细致", "更成熟", "更到位", "更有深度",
    "更实用", "更稳定", "更流畅", "更丰富", "更好", "更优",
    "核对无误", "没有明显问题", "整体不错", "较为清晰", "比较专业",
    "很好", "不错", "优秀", "无误", "清晰", "专业", "准确",
    "中规中矩", "规中矩", "基本合格", "大致", "还算", "值得肯定",
    "有目共睹", "值得一提", "无可挑剔",
    "至关重要", "具有重要意义", "充分体现", "彰显", "有助于",
    "综上所述", "由此可见", "总而言之", "一言以蔽之",
    "值得注意的是", "总的来说", "总体来说", "总体来看", "整体来看",
    "众所周知", "不难看出", "与此同时",
    "一般认为", "业内人士普遍认为", "专家认为", "观察者指出", "有研究显示",
    "很多人以为", "你可能会觉得", "这说明", "这意味着", "换句话说", "说白了",
)

# 备注里用符号/章节号指代位置：普通读者不会用这种方式回查原文
SECTION_REF_RE = re.compile(r"§\s*\d|第\s*\d+\s*[节部分章]|Chapter\s+\d", re.IGNORECASE)

# 标签字段混进备注：整段复制时标签会跟着串到别处
LABEL_MIX_RE = re.compile(r"标签\s*[:：]")

# 备注里用代词称呼两边，或自述核对过程（"我拿原文逐条对过"）：两边一律称"左边""右边"。
# "其他""其它""自我""利他"这类词不是代词，前面那个字命中时不算。
PRONOUN_RE = re.compile(r"(?<![其自利排唯本忘无小大])他|(?<![其])它|你|(?<![自本唯忘无小大])我|她")

# 平台只提供负向标签的维度：好作品靠备注说明，标签栏留空
# D1 指令理解与遵循、D2 材料忠实与事实错误、D3 计算与逻辑，这三维的标签栏只有负向选项
# （见 references/platform-workflow.md 第六节）
NO_POSITIVE_LABEL_DIMS = {"D1", "D2", "D3"}

# 不同维度的备注高度雷同的阈值
NEAR_DUP_RATIO = 0.88

# 两边各自的称呼：报告里 A=左边、B=右边；答题卡里 left=左边、right=右边
SIDE_WORDS = {"A": ("左边", "右边"), "B": ("右边", "左边"),
              "left": ("左边", "右边"), "right": ("右边", "左边")}

# 备注里提到对方时，若对方前面是比较词（"比右边…"），那是对比句，不是只夸对方
COMPARISON_WORDS = ("比", "跟", "和", "与", "像", "同", "不如", "相比", "较", "相对", "参照")

# 非结论选项在报告里的叫法（写进报错消息用）
KIND_WORDS = {"good": "都好", "bad": "都坏", "tie": "平局", "skip": "跳过"}

# ── 去 AI 味（见 references/de-ai-tone.md）────────────────────────────────────

# 翻案腔："不是 X，而是 Y"这一族——同一个动作换任何字面都要改
REVERSAL_RE = re.compile(
    r"不是[^。；;？?！!]{0,24}而是|并非[^。；;？?！!]{0,24}而是|与其说[^。；;？?！!]{0,24}不如说|"
    r"看似[^。；;？?！!]{0,24}实则|表面[^。；;？?！!]{0,24}实际")

# 骨架连接词当路标：句首顶一个连接词，是模型指纹
SKELETON_OPENERS = (
    "首先", "其次", "综上所述", "由此可见", "值得注意的是", "总的来说", "总而言之",
    "总体来看", "整体来看", "一言以蔽之", "此外", "然而", "因此", "与此同时",
    "众所周知", "不难看出", "换句话说", "说白了", "从整体来看", "事实上",
)

# 条末升华：最后一句往上飘
ESCALATION_WORDS = (
    "整体来看", "总的来说", "总体来看", "综上所述", "由此可见", "不难看出",
    "具有重要意义", "具有重要价值", "充分体现", "彰显", "体现了", "体现价值",
    "这才是", "真正可用", "有重要意义",
)

# 解释癖：替读者下结论
EXPLAIN_RE = re.compile(r"这说明|这意味着|换句话说")

# 模糊归因：说不出是哪份来源
MURKY_RE = re.compile(r"一般认为|业内(?:人士)?普遍认为|专家认为|观察者指出|有研究显示|众所周知")

# 三件套：既…又…还 / 不仅…而且…
TRIPLE_CONJ_RE = re.compile(r"既[^。；;]{0,16}又[^。；;]{0,16}(?:还|也)|不仅[^。；;]{0,16}而且")

# 平台标签名：备注里出现标签名，说明是从标签栏抄过来的
PLATFORM_LABELS = (
    "目标或约束违背", "目标约束违背", "明确要求遗漏",
    "材料理解错误", "关键材料遗漏", "外部事实错误",
    "数据计算错误", "产物自相矛盾",
    "专业方法使用不佳", "证据不足", "过度断言", "结论建议价值不佳",
    "专业权威亮点", "洞察深入亮点", "落地实用亮点",
    "信息组织呈现不佳", "表述不清或冗余", "呈现清晰亮点",
    "排版布局不佳", "风格色彩不佳", "版式设计亮点", "风格适配亮点", "素材契合亮点",
    "整体不满足题目要求", "与真实使用场景脱节",
)

# 左右两条备注骨架雷同的阈值（把"左边/右边"抹掉之后比）
MIRROR_RATIO = 0.85

# 一条备注里一句连挂几个顿号算过密（"报价、交期、质保和风险"是 3 个，正常）
DUNHAO_LIMIT = 4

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


def mirror_key(text):
    """抹掉"左边/右边"再比，用来查左右两条是不是同一副骨架。"""
    t = text
    for w in ("左边", "右边", "左侧", "右侧"):
        t = t.replace(w, "□")
    t = re.sub(r"(^|[，,、；;。\s])[AB]([，,、；;。\s]|$)", r"\1\2", t)
    return normalize(t)


def split_sentences(text):
    parts = [p.strip() for p in re.split(r"[。！？!?；;\n]+", text) if p.strip()]
    return parts or ([text.strip()] if text.strip() else [])


def other_side_only(remark, own, other):
    """备注只提对方、没提自己这一边，而且不是"比对方…"的对比句。

    这种备注多半是填错框了：左边的框里写满了夸右边的话。
    """
    if not remark or own in remark or other not in remark:
        return False
    for m in re.finditer(re.escape(other), remark):
        prefix = remark[max(0, m.start() - 2):m.start()]
        if not any(prefix.endswith(w) for w in COMPARISON_WORDS):
            return True
    return False


def dim_kind(d):
    """一个维度判成了什么：good / bad / tie / skip / None。

    - 单选形态（综合满意度）：按单选取值分"都好""都坏"
    - 两行形态：两边都填"平局" → tie（写不出好坏）；两边都填"跳过" → skip
    """
    if d.single:
        v = d.sverdict
        if v == "都好":
            return "good"
        if v == "都坏":
            return "bad"
        if v == "跳过":
            return "skip"
        return None
    a, b = d.rows.get("A"), d.rows.get("B")
    if not a or not b:
        return None
    if a.verdict == b.verdict == "跳过":
        return "skip"
    if a.verdict == b.verdict == "平局":
        return "tie"
    return None


def count_kinds(kinds):
    """数出平局（都好 + 都坏 + 两边都判平局）与跳过各几个。"""
    c = {"good": 0, "bad": 0, "tie": 0, "skip": 0}
    for k in kinds:
        if k in c:
            c[k] += 1
    c["tie_total"] = c["good"] + c["bad"] + c["tie"]
    return c


def question_counts(q):
    """一题里七个维度的平局 / 跳过分布。"""
    return count_kinds(dim_kind(q.dims[key]) for key in DIMS if key in q.dims)


def card_counts(data):
    """一张答题卡里七个维度的平局 / 跳过分布（平台的单选取值就是"都好""都坏"）。"""
    kinds = []
    for d in data.get("dims") or []:
        kinds.append({"都好": "good", "都坏": "bad", "跳过": "skip"}.get(d.get("choice")))
    return count_kinds(kinds)


def non_conclusive_dims(q):
    """一题里被判成非结论（都好／都坏／平局／跳过）的维度。

    返回 [(键, 显示名, 类型)]；平局（report 的"平局"）与答题卡的"都好""都坏"是同一件事。
    """
    out = []
    for key in DIMS:
        d = q.dims.get(key)
        if not d:
            continue
        kind = dim_kind(d)
        if kind in KIND_WORDS:
            out.append((key, d.disp, kind))
    return out


def card_non_conclusive_dims(data):
    """一张答题卡里被判成非结论的维度：[(维度名, 单选取值)]。"""
    return [(d.get("name", "?"), d.get("choice"))
            for d in data.get("dims") or []
            if d.get("choice") in ("都好", "都坏", "跳过")]


def format_counts(c):
    """小结行：平局数（都好、都坏各几个）、跳过数，以及非结论合计与上限。"""
    return ("平局 %d 个（都好 %d、都坏 %d、两边都判平局 %d），跳过 %d 个；"
            "非结论合计 %d 个（上限 %d 个）"
            % (c["tie_total"], c["good"], c["bad"], c["tie"], c["skip"],
               c["tie_total"] + c["skip"], NON_CONCLUSIVE_LIMIT))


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
            # 报告模式没有 options 清单，用常量推断这一维是不是只有负向标签
            cur_d.only_neg = key in NO_POSITIVE_LABEL_DIMS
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
        if "单选" in cells and "总备注" in cells:
            cur_d.single = True
            cur_d.header = cells
            continue
        if cur_d.single:
            if cur_d.sverdict is not None:
                issues.append(Finding("ERROR", i, "DUPLICATE_ROW",
                                      "%s %s 的单选 + 总备注表里出现了两行" % (cur_q.name, cur_d.key)))
            cur_d.sverdict = cells[0].strip()
            cur_d.sremark = clean_remark(cells[1]) if len(cells) > 1 else ""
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
    check_ai_tone(where, remark, line, out)


def check_ai_tone(where, remark, line, out):
    """去 AI 味：句式层与词层的硬信号。规则见 references/de-ai-tone.md。"""
    m = REVERSAL_RE.search(remark)
    if m:
        out.append(Finding("WARN", line, "REVERSAL_TONE",
                           "%s 的备注用了翻案腔 %s：删掉否定铺垫，直接写判断" % (where, m.group(0))))
    for op in SKELETON_OPENERS:
        if remark.startswith(op):
            out.append(Finding("WARN", line, "SKELETON_OPENER",
                               "%s 的备注以骨架连接词 %s 开头：删掉路标词，直接进内容" % (where, op)))
            break
    sentences = split_sentences(remark)
    if sentences:
        last = sentences[-1]
        for w in ESCALATION_WORDS:
            if w in last:
                out.append(Finding("WARN", line, "ESCALATION_END",
                                   "%s 的备注最后一句在升华（%s）：换成后果，或整句删掉" % (where, w)))
                break
    m = EXPLAIN_RE.search(remark)
    if m:
        out.append(Finding("WARN", line, "EXPLAIN_TAIL",
                           "%s 的备注出现解释癖 %s：给证据，别替读者下结论" % (where, m.group(0))))
    m = MURKY_RE.search(remark)
    if m:
        out.append(Finding("WARN", line, "MURKY_ATTRIBUTION",
                           "%s 的备注出现模糊归因 %s：说清是哪份来源，或直接给依据" % (where, m.group(0))))
    n_more = remark.count("更")
    if n_more >= 3:
        out.append(Finding("WARN", line, "TRIPLE_PARALLEL",
                           "%s 的备注里有 %d 个「更」，像三件套排比：砍到一到两项" % (where, n_more)))
    elif TRIPLE_CONJ_RE.search(remark):
        out.append(Finding("WARN", line, "TRIPLE_PARALLEL",
                           "%s 的备注用了「既…又…还」这类三件套句式：砍到一到两项" % where))
    n_dash = remark.count("—")
    if n_dash >= 2:
        out.append(Finding("WARN", line, "DASH_TOO_MANY",
                           "%s 的备注有 %d 个破折号：破折号不做解释补充，改成逗号或另起一句"
                           % (where, n_dash)))
    for sent in sentences:
        if sent.count("、") >= DUNHAO_LIMIT:
            out.append(Finding("WARN", line, "DUNHAO_TOO_MANY",
                               "%s 的备注里一句连挂 %d 个顿号：并列打散句法" % (where, sent.count("、"))))
            break
    for lbl in PLATFORM_LABELS:
        if lbl in remark:
            out.append(Finding("WARN", line, "LABEL_NAME_IN_REMARK",
                               "%s 的备注里出现了标签名「%s」：标签只留在标签栏，备注只写现象"
                               % (where, lbl)))
            break


def check_dim_single(q, d, out):
    """D0 的新形态：一个单选 + 一段总备注，没有标签。"""
    if d.key != "D0":
        out.append(Finding("ERROR", d.line, "SINGLE_ONLY_D0",
                           "%s %s 用了「单选 + 总备注」，这个形态只有 D0 综合满意度用" % (q.name, d.disp)))
        return
    if d.sverdict is None:
        out.append(Finding("ERROR", d.line, "MISSING_ROW",
                           "%s %s 缺单选 + 总备注这一行" % (q.name, d.disp)))
        return
    if d.sverdict not in SINGLE_VERDICTS:
        out.append(Finding("ERROR", d.line, "BAD_VERDICT",
                           "%s %s 的单选 %r 不合法，只能是 %s"
                           % (q.name, d.disp, d.sverdict, " / ".join(SINGLE_VERDICTS))))
    if d.sverdict == "跳过":
        out.append(Finding("ERROR", d.line, "D0_REQUIRED",
                           "%s 的 D0 综合满意度是必填维度，不能跳过" % q.name))
    if not d.sremark:
        out.append(Finding("ERROR", d.line, "D0_NO_REMARK",
                           "%s %s 有单选却没有总备注" % (q.name, d.disp)))
    else:
        check_remark_text("%s %s 总备注" % (q.name, d.disp), d.sremark, d.line, out)


def check_dim(q, d, out):
    """一个维度的全部规则。报告模式与答题卡模式共用这一套。

    两种模式只是喂进来的行不同（报告模式是 A/B 两行，答题卡模式是左/右两块），
    规则本身只有这一份：标签跟着结论走、平局两边都要有依据、备注要有依据。
    """
    if d.single:
        check_dim_single(q, d, out)
        return
    for side in ("A", "B"):
        if side not in d.rows:
            out.append(Finding("ERROR", d.line, "MISSING_ROW",
                               "%s %s 缺少 %s 行" % (q.name, d.disp, q.side_name(side))))
    if "A" not in d.rows or "B" not in d.rows:
        return
    a, b = d.rows["A"], d.rows["B"]

    for r in (a, b):
        if r.verdict not in VERDICTS:
            out.append(Finding("ERROR", r.line, "BAD_VERDICT",
                               "%s %s %s 的结论 %r 不合法，只能是 更好/更差/平局/跳过"
                               % (q.name, d.disp, q.side_name(r.side), r.verdict)))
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
                               "%s %s 结论不自洽：%s=%s、%s=%s（只能是 更好+更差 / 平局+平局 / 跳过+跳过）"
                               % (q.name, d.disp, q.side_name("A"), a.verdict,
                                  q.side_name("B"), b.verdict)))
        return

    if d.key == "D0" and state == "skip":
        out.append(Finding("ERROR", d.line, "D0_REQUIRED",
                           "%s 的 D0 综合满意度是必填维度，不能跳过" % q.name))

    # 同一侧不能同时挂负向和正向标签：一边说有问题、一边说做得好，结论会打架
    for r in (a, b):
        if r.neg and r.pos:
            out.append(Finding("ERROR", r.line, "MIXED_POLARITY_LABELS",
                               "%s %s %s 同时挂了负向标签 %s 和正向标签 %s（同一侧不能既批又夸）"
                               % (q.name, d.disp, q.side_name(r.side),
                                  "；".join(r.neg), "；".join(r.pos))))

    # 勾了标签就必须写备注
    for r in (a, b):
        if (r.neg or r.pos) and not r.remark:
            out.append(Finding("ERROR", r.line, "LABEL_NO_REMARK",
                               "%s %s %s 勾了标签却没写备注" % (q.name, d.disp, q.side_name(r.side))))

    if state == "decided":
        winner = a if a.verdict == "更好" else b
        loser = b if winner is a else a
        if winner.neg:
            out.append(Finding("ERROR", winner.line, "WINNER_NEGATIVE",
                               "%s %s 判 %s 更好，却给它挂了负向标签 %s（标签与结论相反）"
                               % (q.name, d.disp, q.side_name(winner.side), "；".join(winner.neg))))
        if loser.pos:
            out.append(Finding("ERROR", loser.line, "LOSER_POSITIVE",
                               "%s %s 判 %s 更差，却给它挂了正向标签 %s（败方不挂 GOOD）"
                               % (q.name, d.disp, q.side_name(loser.side), "；".join(loser.pos))))
        # 非平局必须两边都有依据：胜方说清好在哪，败方说清差在哪
        for r in (a, b):
            if not r.remark:
                out.append(Finding("ERROR", r.line, "DECIDED_NO_REMARK",
                                   "%s %s 非平局，%s 的备注不能空着，必须写清楚差在哪"
                                   % (q.name, d.disp, q.side_name(r.side))))
        # 非平局必须至少一边有标签。有正向标签的维度（D4–D6）没有这一步就查无依据；
        # 只有负向标签的维度（D1–D3）允许两边都留空：胜方可能只是"在判据上有具体优势"、
        # 败方没有实质缺陷，差异写进备注就行（见 references/judgment.md 3.5）。
        if not any((r.neg or r.pos) and r.remark for r in (a, b)) and not d.only_neg:
            out.append(Finding("ERROR", d.line, "NO_EVIDENCE",
                               "%s %s 非平局，至少一边要挂标签并写备注" % (q.name, d.disp)))
    elif state == "tie":
        for r in (a, b):
            if not r.remark:
                out.append(Finding("ERROR", r.line, "TIE_NEEDS_REMARK",
                                   "%s %s 判平局，%s 也要写备注" % (q.name, d.disp, q.side_name(r.side))))
        if d.only_neg and not any(r.neg or r.pos for r in (a, b)):
            # 平台这一维只有负向标签，双方都没踩负向表现：标签栏只能留空
            if a.remark and b.remark:
                out.append(Finding("WARN", d.line, "NO_POSITIVE_LABEL",
                                   "%s %s 判平局，但该维度平台只有负向标签、双方都没踩负向表现：标签栏留空，靠备注写清各自做法"
                                   % (q.name, d.disp)))
        else:
            for r in (a, b):
                if not (r.neg or r.pos):
                    out.append(Finding("ERROR", r.line, "TIE_NEEDS_LABELS",
                                       "%s %s 判平局，%s 也要挂标签" % (q.name, d.disp, q.side_name(r.side))))
    else:  # skip
        for r in (a, b):
            if r.neg or r.pos:
                out.append(Finding("WARN", r.line, "SKIP_WITH_LABELS",
                                   "%s %s 已跳过，%s 却挂了标签" % (q.name, d.disp, q.side_name(r.side))))
            if not r.remark:
                out.append(Finding("WARN", d.line, "SKIP_NO_REASON",
                                   "%s %s 跳过时没写原因" % (q.name, d.disp)))

    for r in (a, b):
        if r.remark:
            check_remark_text("%s %s %s" % (q.name, d.disp, q.side_name(r.side)),
                              r.remark, r.line, out)

    # 备注只夸另一边：多半是把对方的话填进了这一栏
    for r in (a, b):
        if not r.remark:
            continue
        own, other = SIDE_WORDS[r.side]
        if other_side_only(r.remark, own, other):
            out.append(Finding("WARN", r.line, "REMARK_OTHER_SIDE_ONLY",
                               "%s %s %s 的备注只提到「%s」、没提「%s」：确认是不是填错框"
                               % (q.name, d.disp, q.side_name(r.side), other, own)))

    if state in ("decided", "tie") and a.remark and b.remark \
            and normalize(a.remark) == normalize(b.remark):
        out.append(Finding("ERROR", b.line, "SAME_REMARK_BOTH_SIDES",
                           "%s %s 两边的备注一字不差（平局也要写清各自的表现）" % (q.name, d.disp)))

    check_mirrored(q, d, state, out)


def check_mirrored(q, d, state, out):
    """左右两条备注是同一副骨架：句数、长度、开头都一样，读起来像左右对称。

    跳过维度不算：两边写同一个不适用原因是应该的。
    """
    if state == "skip":
        return
    a, b = d.rows.get("A"), d.rows.get("B")
    if not a or not b or not a.remark or not b.remark:
        return
    ka, kb = mirror_key(a.remark), mirror_key(b.remark)
    if len(ka) < 15 or len(kb) < 15:
        return
    ratio = SequenceMatcher(None, ka, kb).ratio()
    if ratio >= MIRROR_RATIO:
        out.append(Finding("WARN", b.line, "MIRRORED_SKELETON",
                           "%s %s 左右两条备注是同一副骨架（相似度 %.2f）：让一边先给事实、另一边先给后果"
                           % (q.name, d.disp, ratio)))


def d0_tie_value(d0):
    """D0 是不是平局；是的话返回平局的写法（"都好"/"都坏"/"平局"），不是返回 None。"""
    if d0.single:
        return d0.sverdict if d0.sverdict in ("都好", "都坏") else None
    a, b = d0.rows.get("A"), d0.rows.get("B")
    if a and b and a.verdict == b.verdict == "平局":
        return "平局"
    return None


def side_name(winner):
    return "左边" if winner == "A" else "右边"


def check_overall_alignment(where, line, tie, overall_winner, judged, out):
    """整体判断与分维度是否对齐（见 references/judgment.md 第三节）。

    - 硬维度已分出高下，整体却判平局 → 常常是把优缺点对冲掉了
    - 整体判一边好，多数维度却判另一边 → 整体结论多半是随手给的
    """
    hard = [(k, w) for k, w in judged if k in ALL_HARD_DIMS]
    if tie and hard:
        detail = "、".join("%s 判%s好" % (k, side_name(w)) for k, w in hard)
        out.append(Finding("WARN", line, "HARD_DIM_VS_OVERALL",
                           "%s 综合满意度判「%s」，但 %s 已经分出高下："
                           "硬维度已分出高下，整体却判平局；除非备注写清缺陷不影响使用"
                           % (where, tie, detail)))
    if overall_winner:
        n_self = sum(1 for _k, w in judged if w == overall_winner)
        n_other = sum(1 for _k, w in judged if w != overall_winner)
        if n_other > n_self:
            out.append(Finding("WARN", line, "OVERALL_VS_MAJORITY",
                               "%s 综合满意度判%s好，但 %d 个维度判另一边好、只有 %d 个判这一边好："
                               "整体与多数维度不同向，回头重判整体"
                               % (where, side_name(overall_winner), n_other, n_self)))


def check_consistency(q, out):
    d0 = q.dims.get("D0")
    if not d0:
        return
    d0_winner = None
    if d0.single:
        if d0.sverdict == "左边好":
            d0_winner = "A"
        elif d0.sverdict == "右边好":
            d0_winner = "B"
    else:
        if "A" not in d0.rows or "B" not in d0.rows:
            return
        a, b = d0.rows["A"], d0.rows["B"]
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
                           % (q.name, q.side_name(d0_winner), len(judged),
                              q.side_name(judged[0][1]))))
    if not judged and len(non_conclusive_dims(q)) <= NON_CONCLUSIVE_LIMIT:
        # 非结论选项超预算时已经报过 TIE_BUDGET，这里不再重复报一遍
        out.append(Finding("WARN", d0.line, "NO_DIFFERENCE",
                           "%s 七个维度里一个都没分出高下，整题没有结论" % q.name))
    check_overall_alignment(q.name, d0.line, d0_tie_value(d0), d0_winner, judged, out)


def iter_rows(q):
    for key in DIMS:
        d = q.dims.get(key)
        if not d:
            continue
        if d.single and d.sremark:
            yield key, "总", Row("总", d.sverdict or "", [], [], d.sremark, d.line)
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


def check_uniform_length(q, out):
    """一批备注长度几乎一样：真人写东西长短本来就参差。"""
    lengths = [len(r.remark) for _k, _s, r in iter_rows(q) if r.remark]
    if len(lengths) < 6:
        return
    spread = max(lengths) - min(lengths)
    if spread <= 8:
        out.append(Finding("WARN", q.line, "UNIFORM_LENGTH",
                           "%s 的 %d 条备注长度都在 %d–%d 字之间，整齐得像模板：把长度拉开"
                           % (q.name, len(lengths), min(lengths), max(lengths))))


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
        check_uniform_length(q, out)
        check_non_conclusive(q, out)
    check_batch(questions, out)
    out.sort(key=lambda f: (f.line, f.level != "ERROR"))
    return questions, out


def check_non_conclusive(q, out):
    """非结论选项的预算：一张卡七个维度里，都好／都坏／跳过合计最多 NON_CONCLUSIVE_LIMIT 个。

    平局是最后手段：先找差别（对着判据列两边各自的具体表现），
    只要有一边在任一判据上更好就选那一边，只有所有判据都说不出差别才写"都好"。
    """
    hits = non_conclusive_dims(q)
    if len(hits) <= NON_CONCLUSIVE_LIMIT:
        return
    detail = "、".join("%s(%s)" % (disp, KIND_WORDS[kind]) for _k, disp, kind in hits)
    out.append(Finding("ERROR", q.line, "TIE_BUDGET",
                       "%s 七个维度里有 %d 个非结论选项（%s），上限是 %d 个："
                       "平局是最后手段——先找差别，只有所有判据都说不出差别才写「都好」"
                       % (q.name, len(hits), detail, NON_CONCLUSIVE_LIMIT)))


# ── 答题卡校验 ────────────────────────────────────────────────────────────────

# 答题卡的单选取值 → 这一维两边的结论（左边=A、右边=B）。
# 与报告模式的"更好/更差/平局/跳过"一一对应，所以后面能走同一套规则。
CARD_VERDICT_PAIR = {
    "左边好": ("更好", "更差"),
    "右边好": ("更差", "更好"),
    "都好": ("平局", "平局"),
    "都坏": ("平局", "平局"),
    "跳过": ("跳过", "跳过"),
}

# 答题卡模式下，这些共享错误码由答题卡自己的检查报（措辞更贴平台表单），
# 不再重复报一次。
CARD_SUPPRESSED_CODES = frozenset((
    "BAD_VERDICT",          # → CARD_BAD_CHOICE
    "MISSING_ROW",          # → CARD_MISSING_SIDE
    "D0_NO_REMARK",         # → CARD_EMPTY_REMARK
    "TIE_NEEDS_REMARK",     # → CARD_EMPTY_REMARK
    "LABEL_NO_REMARK",      # → CARD_EMPTY_REMARK
    "LABEL_IN_REMARK",      # → CARD_LABEL_IN_REMARK
    "PRONOUN_IN_REMARK",    # → CARD_PRONOUN_IN_REMARK
    "MIRRORED_SKELETON",    # → CARD_MIRRORED
))


def card_tag_polarity(tags):
    """答题卡的一个标签栏拆成（负向标签，正向标签）。

    平台标签名里带「正向」的是正向标签，其余是负向标签
    （D1–D3 只有负向标签，名字里没有后缀）。
    """
    neg = [t for t in tags if POSITIVE_TAG_MARK not in t]
    pos = [t for t in tags if POSITIVE_TAG_MARK in t]
    return neg, pos


def card_to_question(data, out):
    """把一份答题卡转成与评审报告同构的结构，之后走同一套规则。

    结构问题（维度数、单选取值、标签是否在平台清单里、备注框有没有填）
    在这里查；判断问题（标签跟着结论走、平局两边都要有依据、备注文风）
    跟报告模式共用 check_dim / check_consistency。

    返回 (question, remarks)：remarks 是 (维度名, 称呼, 备注正文)，
    供跨维度查重、左右骨架查重用。
    """
    def err(code, msg):
        out.append(Finding("ERROR", 0, code, msg))

    def warn(code, msg):
        out.append(Finding("WARN", 0, code, msg))

    dims = data.get("dims") or []
    q = Question("答题卡", 0, mode="card",
                 sides={"A": "左模型", "B": "右模型"})
    remarks = []

    for i, d in enumerate(dims):
        name = d.get("name", "?")
        choice = d.get("choice")
        if choice not in CARD_CHOICES:
            err("CARD_BAD_CHOICE", "%s：单选 %r 不合法，只能是 %s"
                % (name, choice, " / ".join(CARD_CHOICES)))
        opts = list(d.get("options") or [])
        key = CARD_DIM_KEYS.get(name) or ("D%d" % i if i < len(DIMS) else name)

        dim = Dim(key, name, 0, disp=name)
        # 这一维是不是只有负向标签：看 options 里有没有正向标签
        dim.only_neg = not any(POSITIVE_TAG_MARK in o for o in opts)

        if key == "D0" or ("remark" in d and not d.get("left") and not d.get("right")):
            # 综合满意度：一个单选 + 一个总备注框，没有标签
            r = str(d.get("remark", "")).strip()
            if not r:
                err("CARD_EMPTY_REMARK", "%s：总备注是空的" % name)
            else:
                remarks.append((name, "总", r))
                if "标签" in r:
                    err("CARD_LABEL_IN_REMARK",
                        "%s：总备注里混进了标签字样，标签只写在标签栏" % name)
                m = PRONOUN_RE.search(r)
                if m:
                    err("CARD_PRONOUN_IN_REMARK",
                        "%s：总备注里出现代词「%s」，两边一律称'左边''右边'" % (name, m.group(0)))
            dim.single = True
            dim.sverdict = choice
            dim.sremark = r
            if d.get("left") or d.get("right"):
                err("CARD_SUMMARY_SHAPE", "%s：综合满意度只有一个总备注框，不分左右" % name)
        else:
            if not opts:
                err("CARD_NO_OPTIONS", "%s：缺 options（平台这一维的标签清单）" % name)
            va, vb = CARD_VERDICT_PAIR.get(choice, ("", ""))
            for side, key_side, title in (("left", "A", "左模型"), ("right", "B", "右模型")):
                block = d.get(side)
                if not isinstance(block, dict):
                    err("CARD_MISSING_SIDE", "%s：缺 %s 那一块" % (name, title))
                    continue
                r = str(block.get("remark", "")).strip()
                if not r:
                    err("CARD_EMPTY_REMARK", "%s %s：备注是空的" % (name, title))
                    if choice in CARD_TIES:
                        err("CARD_TIE_NEEDS_REMARK",
                            "%s 判%s，%s 也要写备注" % (name, choice, title))
                else:
                    remarks.append((name, title, r))
                    if "标签" in r:
                        err("CARD_LABEL_IN_REMARK",
                            "%s %s：备注里混进了标签字样，标签只写在标签栏" % (name, title))
                    m = PRONOUN_RE.search(r)
                    if m:
                        err("CARD_PRONOUN_IN_REMARK",
                            "%s %s：备注里出现代词「%s」，两边一律称'左边''右边'"
                            % (name, title, m.group(0)))
                    own, other = SIDE_WORDS[side]
                    if other_side_only(r, own, other):
                        warn("REMARK_OTHER_SIDE_ONLY",
                             "%s %s：备注只提到「%s」、没提「%s」：确认是不是填错框"
                             % (name, title, other, own))
                tags = list(block.get("tags") or [])
                for t in tags:
                    if t not in opts:
                        err("CARD_BAD_TAG", "%s %s：标签 %r 不在平台清单里" % (name, title, t))
                neg, pos = card_tag_polarity(tags)
                dim.rows[key_side] = Row(key_side, va if key_side == "A" else vb,
                                         neg, pos, r, 0, disp=title)
        if key in q.dims:
            err("CARD_DUP_DIM", "%s：维度重复了（%r 出现了两次）" % (name, name))
        q.dims[key] = dim
    return q, remarks


def check_card(data):
    """校验一份答题卡 JSON（见 assets/card-example.json）。

    答题卡和评审报告走同一套判断规则：先把答题卡转成报告的结构，
    再用 check_dim / check_consistency 查标签与结论是否对得上、备注写得够不够。
    平台表单特有的问题（单选取值、标签是否在清单里、备注框空没空）单独查。
    """
    out = []

    def err(code, msg):
        out.append(Finding("ERROR", 0, code, msg))

    def warn(code, msg):
        out.append(Finding("WARN", 0, code, msg))

    dims = data.get("dims") or []
    if len(dims) != 7:
        err("CARD_DIM_COUNT", "答题卡有 %d 个维度，平台是 7 个" % len(dims))

    q, remarks = card_to_question(data, out)

    # 判断规则：与评审报告共用同一套
    # 标签跟着结论走、平局两边都要有依据、非平局要有标签、备注文风，
    # 全部走 check_dim / check_consistency。
    shared = []
    for key in DIMS:
        d = q.dims.get(key)
        if d is not None:
            check_dim(q, d, shared)
    check_consistency(q, shared)

    for f in shared:
        if f.code in CARD_SUPPRESSED_CODES:
            continue
        if f.level == "ERROR":
            err(f.code, f.msg)
        else:
            warn(f.code, f.msg)

    # 跨维度备注不雷同
    seen = {}
    for name, side, r in remarks:
        k = normalize(r)
        if k in seen and seen[k][0] != name:
            err("CARD_CROSS_DIM_DUP",
                "%s %s 的备注与 %s %s 完全相同（不同维度要写各自的对应表现）"
                % (name, side, seen[k][0], seen[k][1]))
        else:
            seen.setdefault(k, (name, side))
    for i in range(len(remarks)):
        for j in range(i + 1, len(remarks)):
            n1, s1, r1 = remarks[i]
            n2, s2, r2 = remarks[j]
            if n1 == n2:
                if s1 == s2:
                    continue
                ratio = SequenceMatcher(None, mirror_key(r1), mirror_key(r2)).ratio()
                if ratio >= MIRROR_RATIO:
                    warn("CARD_MIRRORED",
                         "%s：左右两条备注是同一副骨架（相似度 %.2f）" % (n1, ratio))
                continue
            a, b = normalize(r1), normalize(r2)
            if len(a) < 20 or len(b) < 20:
                continue
            ratio = SequenceMatcher(None, a, b).ratio()
            if ratio >= NEAR_DUP_RATIO:
                warn("CARD_CROSS_DIM_NEAR_DUP",
                     "%s %s 的备注与 %s %s 几乎一样（相似度 %.2f），不同维度要写各自的对应表现"
                     % (n2, s2, n1, s1, ratio))

    # 非结论选项的预算：都好／都坏／跳过合计最多 NON_CONCLUSIVE_LIMIT 个
    hits = card_non_conclusive_dims(data)
    if len(hits) > NON_CONCLUSIVE_LIMIT:
        detail = "、".join("%s(%s)" % (name, choice) for name, choice in hits)
        err("TIE_BUDGET",
            "答题卡七个维度里有 %d 个非结论选项（%s），上限是 %d 个："
            "平局是最后手段——先找差别，只有所有判据都说不出差别才写「都好」"
            % (len(hits), detail, NON_CONCLUSIVE_LIMIT))
    return out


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
| A | 更好 | | | 材料里的退货率 3.2% 用上了，结论里也引了这个数 |
| B | 更差 | 关键材料遗漏 | | 促销标记那一列没用上，结论里也没提 |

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

# 新形态：D0 是一个单选 + 一段总备注，没有标签
CLEAN2 = """# 标注评审报告

## Q1 库存周转分析

### D0 综合满意度

| 单选 | 总备注 |
| --- | --- |
| 左边好 | 左边按 SKU 给出周转天数与补货优先级，采购能直接照着做；右边只汇总了库存金额，采购看完还得自己排一遍。 |

### D1 指令理解与遵循

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更好 | | | 题目要求的按仓库拆分也做了，四个仓各一张表 |
| B | 更差 | 明确要求遗漏 | | 只有全国汇总，缺题目点名要的按仓库拆分 |

### D2 材料忠实与事实错误

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更好 | | | 材料里的退货率 3.2% 用上了，结论里也引了这个数 |
| B | 更差 | 关键材料遗漏 | | 促销标记那一列没用上，结论里也没提 |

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
    "REMARK_DUP_RATE", "PRONOUN_IN_REMARK", "DECIDED_NO_REMARK",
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
    "SECTION_REF", "LABEL_IN_REMARK", "REMARK_NEAR_DUP",
}

# 第五组正例：D1、D2、D3 三个硬维度判了一边好，但两边都没挂标签。
# 这三维平台只有负向标签：胜方只是"在判据上有具体优势"（多一份讲述提示、多标一个口径），
# 败方没有实质缺陷，就不该硬造负向标签——标签栏两边都留空，差异写进备注。
# 这不是错误、也不报警告（见 references/judgment.md 3.5）。
NO_LABEL_NON_TIE = """# 标注评审报告

## Q1 只有负向标签的维度判一边好

### D0 综合满意度

| 单选 | 总备注 |
| --- | --- |
| 左边好 | 左边按 SKU 给了周转天数和补货优先级，采购能直接照着做；右边只列了三种排期方案的成本区间，还得自己挑一个。 |

### D1 指令理解与遵循

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更好 | | | 题目点名的三样都交了，左边还多给了一份讲述提示 |
| B | 更差 | | | 三样都齐，只是没写讲述提示，汇报前得自己再补一段 |

### D2 材料忠实与事实错误

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更好 | | | 退货率 3.2% 用上了，还标了取数口径是哪个分母 |
| B | 更差 | | | 退货率 3.2% 也用上了，只是没标口径，读者得自己回表头核 |

### D3 计算与逻辑

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更好 | | | 周转天数用日均销量口径，分子分母都写在公式旁边 |
| B | 更差 | | | 周转天数也是日均销量口径，只是没写分子分母，读者得自己回表里核 |

### D4 专业与价值

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更好 | | 落地实用亮点 | 给了 20 个 SKU 的优先级和本周调拨安排，采购照着做就行 |
| B | 更差 | 结论建议价值不佳 | | 只列了三种排期方案和成本区间，没说该选哪个，也没说为什么这么选 |

### D5 信息呈现

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更好 | | 呈现清晰亮点 | 四张表按仓库分列，表头统一，重点行加粗 |
| B | 更差 | 信息组织呈现不佳 | | 金额与周转天数混在同一列，读者得自己拆 |

### D6 视觉美感

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更好 | | 版式设计亮点 | 标题层级收成两级，表格与勾选清单样式统一 |
| B | 更差 | 风格色彩不佳 | | 配色只有两种灰，重点行没加粗，读者得逐行找 |
"""

EXPECTED_IN_NO_LABEL_NON_TIE = set()

# 第三组反例：去 AI 味规则（全部是警告级）
DIRTY3 = """# 标注评审报告

## Q1 AI 味反例

### D0 综合满意度

| 单选 | 总备注 |
| --- | --- |
| 都好 | 两边都能用。左边不是内容更差，而是排版没跟着正文改，整体来看更符合实际使用需求。 |

### D1 指令理解与遵循

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更差 | 明确要求遗漏 | | 首先按仓库拆分这一步就漏了，四个仓只给了一张总表。 |
| B | 更好 | | | 四个仓各一张表，题目点名要的在里面。 |

### D2 材料忠实与事实错误

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更差 | 关键材料遗漏 | | 这说明这一处并没有真正理解题意：退货率列在材料里，结论里没提。 |
| B | 更好 | | | 材料里的退货率列用上了，结论也引了 3.2% 这个数。 |

### D3 计算与逻辑

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更差 | 数据计算错误 | | 一般认为推理更完整，但周转天数用期末库存除以月销量，量纲不对。 |
| B | 更好 | | | 周转天数用日均销量口径，与表头写的一致。 |

### D4 专业与价值

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更差 | 证据不足/过度断言 | | 左边断言库存积压严重，属于证据不足一类，但没给任何数据支撑。 |
| B | 更好 | | 洞察深入亮点 | 右边更完整、更清晰，也更方便核对。 |

### D5 信息呈现

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更好 | | 呈现清晰亮点 | 左边报价、交期、质保都列了，核对时不用回头问。 |
| B | 更差 | 信息组织呈现不佳 | | 右边报价、交期、质保都列了，核对时不用回头问。 |

### D6 视觉美感

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更差 | 排版布局不佳 | | 左边在配色、字号、留白、图标、间距这几项都没动。 |
| B | 更好 | | 版式设计亮点 | 右边这几项都动了——标题层级统一，公式也单独居中——看版式没问题。 |
"""

EXPECTED_IN_DIRTY3 = {
    "REVERSAL_TONE", "SKELETON_OPENER", "ESCALATION_END", "EXPLAIN_TAIL",
    "MURKY_ATTRIBUTION", "TRIPLE_PARALLEL", "DASH_TOO_MANY", "DUNHAO_TOO_MANY",
    "LABEL_NAME_IN_REMARK", "MIRRORED_SKELETON",
}

# 第四组正例：一张卡里只有一个非结论选项（跳过），其余六维都分出了高下，
# 而且整体结论与分维度同向。
CLEAN3 = """# 标注评审报告

## Q1 判断标准正例

### D0 综合满意度

| 单选 | 总备注 |
| --- | --- |
| 左边好 | 左边按 SKU 给了周转天数和补货优先级，采购能直接照着做；右边只列了三种排期方案的成本区间，还得自己挑一个。 |

### D1 指令理解与遵循

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更好 | | | 题目点名的按仓库拆分做全了，四个仓各一张表 |
| B | 更差 | 明确要求遗漏 | | 只有全国汇总，缺题目点名要的按仓库拆分 |

### D2 材料忠实与事实错误

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更好 | | | 材料里的退货率 3.2% 用上了，结论里也引了这个数 |
| B | 更差 | 关键材料遗漏 | | 促销标记那一列没用上，结论里也没提 |

### D3 计算与逻辑

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 跳过 | | | 题目只做定性描述，两边都没有可核的数 |
| B | 跳过 | | | 题目没给数值口径，这一维两边都无从核起 |

### D4 专业与价值

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更好 | | 落地实用亮点 | 给了 20 个 SKU 的优先级和本周调拨安排，采购照着做就行 |
| B | 更差 | 结论建议价值不佳 | | 只列了三种排期方案和成本区间，没说该选哪个，也没说为什么这么选 |

### D5 信息呈现

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更好 | | 呈现清晰亮点 | 四张表按仓库分列，表头统一，重点行加粗 |
| B | 更差 | 信息组织呈现不佳 | | 金额与周转天数混在同一列，读者得自己拆 |

### D6 视觉美感

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更好 | | 版式设计亮点 | 标题层级收成两级，表格与勾选清单样式统一 |
| B | 更差 | 风格色彩不佳 | | 配色只有两种灰，重点行没加粗，读者得逐行找 |
"""

# 第五组正例：平台自查六条里的机器可判部分都不该报错。
# 两条备注故意提到对方，但都带比较词（"比右边…""比左边…"），是对比句不是填错框。
CLEAN4 = """# 标注评审报告

## Q1 自查六条正例

### D0 综合满意度

| 单选 | 总备注 |
| --- | --- |
| 左边好 | 左边按 SKU 给出周转天数与补货优先级，采购可以直接照着做；右边只汇总了库存金额，采购看完还得自己排一遍。 |

### D1 指令理解与遵循

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更好 | | | 题目要求的按仓库拆分也做了，四个仓各一张表 |
| B | 更差 | 明确要求遗漏 | | 只有全国汇总，缺题目点名要的按仓库拆分 |

### D2 材料忠实与事实错误

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更好 | | | 材料里的退货率 3.2% 用上了，结论里也引了这个数 |
| B | 更差 | 关键材料遗漏 | | 退货率那一列没用上，结论里也没提 |

### D3 计算与逻辑

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更好 | | | 周转天数用日均销量口径，与表头写的期初库存对得上 |
| B | 更差 | 数据计算错误 | | 周转天数用期末库存除以月销量，量纲不对 |

### D4 专业与价值

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更好 | | 落地实用亮点 | 给了 20 个 SKU 的优先级和本周调拨安排，采购照着做就行 |
| B | 更差 | 结论建议价值不佳 | | 只列了三种排期方案和成本区间，没说该选哪个，也没说为什么这么选 |

### D5 信息呈现

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更好 | | 呈现清晰亮点 | 四张表按仓库分列，表头统一，重点行加粗 |
| B | 更差 | 信息组织呈现不佳 | | 金额与周转天数混在同一列，读者得自己拆 |

### D6 视觉美感

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更好 | | 版式设计亮点 | 配色比右边的统一，标题层级也收拢成两级 |
| B | 更差 | 风格色彩不佳 | | 字号比左边大一档，读者得重新适应 |
"""

# 第四组反例：硬维度已分出高下，整体却判平局
DIRTY4 = """# 标注评审报告

## Q1 整体与硬维度打架

### D0 综合满意度

| 单选 | 总备注 |
| --- | --- |
| 都好 | 两边都能用：左边按 SKU 给周转天数，右边把三种排期方案的成本区间列齐。 |

### D1 指令理解与遵循

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更好 | | | 题目点名的按仓库拆分做全了，四个仓各一张表 |
| B | 更差 | 明确要求遗漏 | | 按仓库拆分只做了华南仓，其余三个仓并进总表，读者拿不到分仓数据。 |

### D2 材料忠实与事实错误

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更好 | | | 材料里的退货率 3.2% 用上了，结论里也引了这个数。 |
| B | 更差 | 材料理解错误或幻觉 | | 均值表里 StepSearch 那行填的是 HotpotQA 的单项值，原表 Avg 那栏是空的。 |

### D3 计算与逻辑

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更好 | | | 周转天数用日均销量口径，和表头写的期初库存对得上 |
| B | 更差 | 数据计算错误 | | 补货量按平均销量乘 30 天算，材料给的是 45 天的口径。 |

### D4 专业与价值

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更好 | | 落地实用亮点 | 给了 20 个 SKU 的优先级和本周调拨安排，采购照着做就行 |
| B | 更差 | 结论建议价值不佳 | | 只列了三种排期方案和成本区间，没说该选哪个，也没说为什么这么选 |

### D5 信息呈现

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更好 | | 呈现清晰亮点 | 四张表按仓库分列，表头统一，重点行加粗 |
| B | 更差 | 表述不清或冗余 | | 开头的元信息表和摘要重复了一遍，读者读到第二段才知道主题是什么。 |

### D6 视觉美感

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更好 | | 版式设计亮点 | 标题层级收成两级，表格与勾选清单样式统一 |
| B | 更差 | 风格色彩不佳 | | 配色只有两种灰，重点行没加粗，读者得逐行找 |
"""

EXPECTED_IN_DIRTY4 = {"HARD_DIM_VS_OVERALL"}

# 第五组反例：整体判一边好，多数维度却判另一边
DIRTY5 = """# 标注评审报告

## Q1 整体与多数维度打架

### D0 综合满意度

| 单选 | 总备注 |
| --- | --- |
| 左边好 | 左边按 SKU 给出周转天数与补货优先级，采购可以直接照着做。 |

### D1 指令理解与遵循

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更差 | 明确要求遗漏 | | 只有全国汇总，缺题目点名要的按仓库拆分。 |
| B | 更好 | | | 四个仓各一张表，题目要的分仓数据都在。 |

### D2 材料忠实与事实错误

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更差 | 材料理解错误或幻觉 | | 均值表里 StepSearch 那行填的是 HotpotQA 的单项值，原表 Avg 那栏是空的。 |
| B | 更好 | | | 退货率 3.2% 那一列用上了，结论里也引了这个数。 |

### D3 计算与逻辑

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更差 | 数据计算错误 | | 周转天数用期末库存除以月销量，量纲不对。 |
| B | 更好 | | | 周转天数用日均销量口径，和表头写的一致。 |

### D4 专业与价值

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更差 | 证据不足/过度断言 | | 断言库存积压严重，但没给任何数据支撑。 |
| B | 更好 | | | 给了三种排期方案和对应的成本区间。 |

### D5 信息呈现

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更好 | | 呈现清晰亮点 | 四张表按仓库分列，表头统一，重点行加粗。 |
| B | 更差 | 信息组织呈现不佳 | | 金额与周转天数混在同一列，读者得自己拆。 |

### D6 视觉美感

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 跳过 | | | 题目是纯数据表，没有版式设计空间 |
| B | 跳过 | | | 题目是纯数据表，没有版式设计空间 |
"""

EXPECTED_IN_DIRTY5 = {"OVERALL_VS_MAJORITY"}

# 第六组反例：平台自查六条里机器能判的三条
#   Q1 备注只夸另一边（填错框）+ 非平局有一边备注空着
#   Q2 六个维度里五个判「跳过」
#   Q3 七个维度里五个判平局
DIRTY6 = """# 标注评审报告

## Q1 填错框与空备注

### D0 综合满意度

| 单选 | 总备注 |
| --- | --- |
| 左边好 | 左边按 SKU 给出周转天数与补货优先级；右边只汇总了库存金额，采购看完还得自己排一遍。 |

### D1 指令理解与遵循

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更好 | | | 右边把四个仓各拆一张表，采购直接照着用就行。 |
| B | 更差 | 明确要求遗漏 | | 只有全国汇总，缺题目点名要的按仓库拆分。 |

### D2 材料忠实与事实错误

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更好 | | |  |
| B | 更差 | 关键材料遗漏 | | 退货率那一列没用上，结论里也没引这个数。 |

### D3 计算与逻辑

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更好 | | | 周转天数用日均销量口径，与表头写的期初库存对得上。 |
| B | 更差 | 数据计算错误 | | 周转天数用期末库存除以月销量，量纲不对。 |

### D4 专业与价值

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更好 | | 落地实用亮点 | 给了 20 个 SKU 的优先级和本周调拨安排，采购照着做就行。 |
| B | 更差 | 结论建议价值不佳 | | 只列了三种排期方案和成本区间，没说该选哪个，也没说为什么这么选。 |

### D5 信息呈现

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更好 | | 呈现清晰亮点 | 四张表按仓库分列，表头统一，重点行加粗。 |
| B | 更差 | 信息组织呈现不佳 | | 金额与周转天数混在同一列，读者得自己拆开。 |

### D6 视觉美感

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 跳过 | | | 题目是纯数据表，没有版式设计空间。 |
| B | 跳过 | | | 题目是纯数据表，没有版式设计空间。 |

## Q2 几乎全部跳过

### D0 综合满意度

| 单选 | 总备注 |
| --- | --- |
| 都好 | 两边都能直接用：左边按 SKU 给周转天数，右边把三种排期方案的成本区间列齐。 |

### D1 指令理解与遵循

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 跳过 | | | 题目只要一张表，指令维度两边无从比较。 |
| B | 跳过 | | | 题目只要一张表，指令维度两边无从比较。 |

### D2 材料忠实与事实错误

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 跳过 | | | 材料里没有可核对的数值，事实维度不适用。 |
| B | 跳过 | | | 材料里没有可核对的数值，事实维度不适用。 |

### D3 计算与逻辑

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 跳过 | | | 题目只做定性描述，不涉及任何计算。 |
| B | 跳过 | | | 题目只做定性描述，不涉及任何计算。 |

### D4 专业与价值

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 跳过 | | | 评分口径由出题方给定，两边都是照抄，不必分高下。 |
| B | 跳过 | | | 评分口径由出题方给定，两边都是照抄，不必分高下。 |

### D5 信息呈现

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 跳过 | | | 产物是一段纯文本，没有排版维度可评。 |
| B | 跳过 | | | 产物是一段纯文本，没有排版维度可评。 |

### D6 视觉美感

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更好 | | 版式设计亮点 | 标题层级、表格、勾选清单统一，公式用 LaTeX 块单独居中。 |
| B | 更差 | 风格色彩不佳 | | 配色只有两种灰，重点行没加粗，读者得逐行找。 |

## Q3 平局过半

### D0 综合满意度

| 单选 | 总备注 |
| --- | --- |
| 都好 | 两边都够用：左边把补货优先级排到了具体 SKU，右边把三种排期的成本区间列全了。 |

### D1 指令理解与遵循

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 平局 | | | 题目点名的三样都交了：分仓表、备份页、讲述提示。 |
| B | 平局 | | | 同样三样都齐，只是仓库切分和页序换了种排法。 |

### D2 材料忠实与事实错误

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 平局 | | | 材料里的退货率 3.2% 用上了，结论里也引了这个数。 |
| B | 平局 | | | 促销标记落到了分析里，读完看得出促销的影响。 |

### D3 计算与逻辑

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 平局 | | | 周转天数用日均销量口径，和表头写的期初库存对得上。 |
| B | 平局 | | | 补货量按材料给的 45 天口径乘平均销量。 |

### D4 专业与价值

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 更好 | | 落地实用亮点 | 补货优先级排到了具体 SKU，还标了本周调拨的仓。 |
| B | 更差 | 结论建议价值不佳 | | 三种排期方案和成本区间列了，没说该选哪一种。 |

### D5 信息呈现

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 平局 | | 呈现清晰亮点 | 四张表按仓库分列，重点行加了底色。 |
| B | 平局 | | 呈现清晰亮点 | 开头的元信息表和摘要各占一段，读者读到第二段才知道主题。 |

### D6 视觉美感

| 模型 | 结论 | 负向标签 | 正向标签 | 备注 |
| --- | --- | --- | --- | --- |
| A | 跳过 | | | 两边的产物都是数据表，没有版式设计可评。 |
| B | 跳过 | | | 两边的产物都是数据表，没有版式设计可评。 |
"""

EXPECTED_IN_DIRTY6 = {"REMARK_OTHER_SIDE_ONLY", "DECIDED_NO_REMARK", "TIE_BUDGET"}

CARD_CLEAN = {
    "question": "库存周转分析",
    "battleId": "b-1",
    "left": "模型 1",
    "right": "模型 2",
    "dims": [
        {"name": "综合满意度", "choice": "左边好",
         "remark": "左边按 SKU 给出周转天数与补货优先级，右边只汇总了库存金额。"},
        {"name": "指令理解与遵循", "choice": "左边好",
         "options": ["目标或约束违背", "明确要求遗漏"],
         "left": {"remark": "题目要求的按仓库拆分也做了，四个仓各一张表。", "tags": []},
         "right": {"remark": "只有全国汇总，缺题目点名要的按仓库拆分。", "tags": ["明确要求遗漏"]}},
        {"name": "材料忠实与事实错误", "choice": "都坏",
         "options": ["材料理解错误或幻觉", "关键材料遗漏", "外部事实错误"],
         "left": {"remark": "材料里的退货率列没用上，结论也没提。", "tags": ["关键材料遗漏"]},
         "right": {"remark": "促销标记那一列也没用上，结论里同样没提。", "tags": ["关键材料遗漏"]}},
        {"name": "计算与逻辑", "choice": "左边好",
         "options": ["数据计算错误", "产物自相矛盾"],
         "left": {"remark": "周转天数用日均销量口径，与表头写的一致。", "tags": []},
         "right": {"remark": "周转天数用期末库存除以月销量，量纲不对。", "tags": ["数据计算错误"]}},
        {"name": "专业与价值", "choice": "左边好",
         "options": ["专业方法使用不佳·负向", "证据不足/过度断言·负向",
                     "结论建议价值不佳·负向", "落地实用亮点·正向"],
         "left": {"remark": "给了 20 个 SKU 的优先级和本周调拨安排。", "tags": ["落地实用亮点·正向"]},
         "right": {"remark": "只列了三种排期方案和成本区间，没说该选哪一种。", "tags": ["结论建议价值不佳·负向"]}},
        {"name": "信息呈现", "choice": "左边好",
         "options": ["信息组织呈现不佳·负向", "呈现清晰亮点·正向"],
         "left": {"remark": "四张表按仓库分列，表头统一，重点行加粗。", "tags": ["呈现清晰亮点·正向"]},
         "right": {"remark": "金额与周转天数混在同一列，读者得自己拆。", "tags": ["信息组织呈现不佳·负向"]}},
        {"name": "视觉美感", "choice": "左边好",
         "options": ["排版布局不佳·负向", "版式设计亮点·正向"],
         "left": {"remark": "标题层级、表格、勾选清单挺统一，公式单独居中。", "tags": ["版式设计亮点·正向"]},
         "right": {"remark": "第 3 页的表格列宽被数字撑开，行高比别页多出一截。", "tags": ["排版布局不佳·负向"]}},
    ],
}

CARD_DIRTY = {
    "question": "答题卡反例",
    "battleId": "b-2",
    "left": "模型 1",
    "right": "模型 2",
    "dims": [
        {"name": "综合满意度", "choice": "左边好",
         "remark": "我核过原文，它没跟着抄。",
         "left": {"remark": "", "tags": []}, "right": {"remark": "", "tags": []}},
        {"name": "指令理解与遵循", "choice": "两边都好",
         "options": ["明确要求遗漏"],
         "left": {"remark": "标签：明确要求遗漏，这里没做。", "tags": ["明确要求遗漏"]},
         "right": {"remark": "同一句备注", "tags": []}},
        {"name": "材料忠实与事实错误", "choice": "都好",
         "options": ["关键材料遗漏"],
         "left": {"remark": "同一句备注", "tags": []},
         "right": {"remark": "别的备注", "tags": []}},
        {"name": "计算与逻辑", "choice": "都好",
         "options": ["数据计算错误"],
         "left": {"remark": "", "tags": ["数据计算错误"]},
         "right": {"remark": "右边备注", "tags": []}},
        {"name": "专业与价值", "choice": "都好",
         "options": ["落地实用亮点·正向"],
         "left": {"remark": "左边专业备注", "tags": ["落地实用亮点·正向"]},
         "right": {"remark": "右边专业备注", "tags": []}},
        {"name": "信息呈现", "choice": "都好",
         "options": ["呈现清晰亮点·正向"],
         "left": {"remark": "左边呈现备注", "tags": ["版式设计亮点·正向"]},
         "right": {"remark": "右边呈现备注", "tags": []}},
    ],
}

EXPECTED_IN_CARD_DIRTY = {
    "CARD_DIM_COUNT", "CARD_BAD_CHOICE", "CARD_BAD_TAG", "CARD_LABEL_IN_REMARK",
    "CARD_PRONOUN_IN_REMARK", "CARD_CROSS_DIM_DUP", "CARD_TIE_NEEDS_REMARK",
    "CARD_SUMMARY_SHAPE", "TIE_BUDGET",
}

# 答题卡反例：整体判一边好，多数维度却判另一边
CARD_DIRTY2 = {
    "question": "答题卡反例（整体与多数维度打架）",
    "battleId": "b-3",
    "left": "模型 1",
    "right": "模型 2",
    "dims": [
        {"name": "综合满意度", "choice": "左边好",
         "remark": "左边按 SKU 给出周转天数与补货优先级，采购可以直接照着做。"},
        {"name": "指令理解与遵循", "choice": "右边好",
         "options": ["目标或约束违背", "明确要求遗漏"],
         "left": {"remark": "只有全国汇总，缺题目点名要的按仓库拆分。", "tags": ["明确要求遗漏"]},
         "right": {"remark": "四个仓各一张表，题目要的分仓数据都在。", "tags": []}},
        {"name": "材料忠实与事实错误", "choice": "右边好",
         "options": ["材料理解错误或幻觉", "关键材料遗漏", "外部事实错误"],
         "left": {"remark": "均值表里 StepSearch 那行填的是 HotpotQA 的单项值。", "tags": ["材料理解错误或幻觉"]},
         "right": {"remark": "退货率 3.2% 那一列用上了，结论里也引了这个数。", "tags": []}},
        {"name": "计算与逻辑", "choice": "右边好",
         "options": ["数据计算错误", "产物自相矛盾"],
         "left": {"remark": "周转天数用期末库存除以月销量，量纲不对。", "tags": ["数据计算错误"]},
         "right": {"remark": "周转天数用日均销量口径，和表头写的一致。", "tags": []}},
        {"name": "专业与价值", "choice": "左边好",
         "options": ["专业方法使用不佳·负向", "落地实用亮点·正向"],
         "left": {"remark": "给了 20 个 SKU 的优先级和本周调拨安排。", "tags": ["落地实用亮点·正向"]},
         "right": {"remark": "只列了三种排期方案和对应的成本区间。", "tags": []}},
        {"name": "信息呈现", "choice": "都好",
         "options": ["信息组织呈现不佳·负向", "呈现清晰亮点·正向"],
         "left": {"remark": "四张表按仓库分列，表头统一，重点行加粗。", "tags": ["呈现清晰亮点·正向"]},
         "right": {"remark": "开头一张元信息表，实验部分先给结论再给全表。", "tags": ["呈现清晰亮点·正向"]}},
        {"name": "视觉美感", "choice": "左边好",
         "options": ["排版布局不佳·负向", "版式设计亮点·正向"],
         "left": {"remark": "标题层级、表格、勾选清单挺统一，公式单独居中。", "tags": ["版式设计亮点·正向"]},
         "right": {"remark": "开头一个引用块把用途和时长说清了，公式没单独排版。", "tags": []}},
    ],
}

EXPECTED_IN_CARD_DIRTY2 = {"OVERALL_VS_MAJORITY"}

# 答题卡反例：硬维度已分出高下，整体却判平局
CARD_DIRTY3 = {
    "question": "答题卡反例（整体判平局但硬维度分出高下）",
    "battleId": "b-4",
    "left": "模型 1",
    "right": "模型 2",
    "dims": [
        {"name": "综合满意度", "choice": "都好",
         "remark": "两边都够用，分不出高下。"},
        {"name": "指令理解与遵循", "choice": "左边好",
         "options": ["目标或约束违背", "明确要求遗漏"],
         "left": {"remark": "题目点名要的按仓库拆分做全了，四个仓各一张表。", "tags": []},
         "right": {"remark": "按仓库拆分只做了华南仓，其余三个仓并进总表。", "tags": ["明确要求遗漏"]}},
        {"name": "材料忠实与事实错误", "choice": "左边好",
         "options": ["材料理解错误或幻觉", "关键材料遗漏", "外部事实错误"],
         "left": {"remark": "退货率 3.2% 那一列用上了，结论里也引了这个数。", "tags": []},
         "right": {"remark": "均值表里 StepSearch 那行填的是 HotpotQA 的单项值。", "tags": ["材料理解错误或幻觉"]}},
        {"name": "计算与逻辑", "choice": "左边好",
         "options": ["数据计算错误", "产物自相矛盾"],
         "left": {"remark": "周转天数用日均销量口径，和表头写的一致。", "tags": []},
         "right": {"remark": "周转天数用期末库存除以月销量，量纲不对。", "tags": ["数据计算错误"]}},
        {"name": "专业与价值", "choice": "左边好",
         "options": ["专业方法使用不佳·负向", "落地实用亮点·正向"],
         "left": {"remark": "给了 20 个 SKU 的优先级和本周调拨安排。", "tags": ["落地实用亮点·正向"]},
         "right": {"remark": "只列了三种排期方案和成本区间，没说该选哪一种。", "tags": []}},
        {"name": "信息呈现", "choice": "左边好",
         "options": ["信息组织呈现不佳·负向", "呈现清晰亮点·正向"],
         "left": {"remark": "四张表按仓库分列，表头统一，重点行加粗。", "tags": ["呈现清晰亮点·正向"]},
         "right": {"remark": "金额与周转天数混在同一列，读者得自己拆。", "tags": ["信息组织呈现不佳·负向"]}},
        {"name": "视觉美感", "choice": "左边好",
         "options": ["排版布局不佳·负向", "版式设计亮点·正向"],
         "left": {"remark": "标题层级、表格、勾选清单挺统一，公式单独居中。", "tags": ["版式设计亮点·正向"]},
         "right": {"remark": "第 3 页的表格列宽被数字撑开，行高比别页多出一截。", "tags": ["排版布局不佳·负向"]}},
    ],
}

EXPECTED_IN_CARD_DIRTY3 = {"HARD_DIM_VS_OVERALL"}

# 答题卡反例：备注只夸另一边 + 平局过半
CARD_DIRTY4 = {
    "question": "答题卡反例（填错框与平局过半）",
    "battleId": "b-5",
    "left": "模型 1",
    "right": "模型 2",
    "dims": [
        {"name": "综合满意度", "choice": "左边好",
         "remark": "左边按 SKU 给出周转天数与补货优先级，右边只汇总了库存金额。"},
        {"name": "指令理解与遵循", "choice": "左边好",
         "options": ["明确要求遗漏"],
         "left": {"remark": "右边把四个仓各拆一张表，采购直接照着用。", "tags": []},
         "right": {"remark": "只有全国汇总，缺题目点名要的按仓库拆分。", "tags": ["明确要求遗漏"]}},
        {"name": "材料忠实与事实错误", "choice": "都好",
         "options": ["关键材料遗漏"],
         "left": {"remark": "材料里的退货率列没用上，结论也没提。", "tags": []},
         "right": {"remark": "促销标记那一列也没用上，结论里同样没提。", "tags": []}},
        {"name": "计算与逻辑", "choice": "都好",
         "options": ["数据计算错误"],
         "left": {"remark": "周转天数用日均销量口径，与表头写的一致。", "tags": []},
         "right": {"remark": "周转天数用期末库存除以月销量，量纲不对。", "tags": []}},
        {"name": "专业与价值", "choice": "都好",
         "options": ["落地实用亮点·正向"],
         "left": {"remark": "给了 20 个 SKU 的优先级和本周调拨安排。", "tags": []},
         "right": {"remark": "给了三种排期方案和对应的成本区间。", "tags": []}},
        {"name": "信息呈现", "choice": "都好",
         "options": ["呈现清晰亮点·正向"],
         "left": {"remark": "四张表按仓库分列，表头统一，重点行加粗。", "tags": []},
         "right": {"remark": "金额与周转天数混在同一列，读者得自己拆。", "tags": []}},
        {"name": "视觉美感", "choice": "都好",
         "options": ["版式设计亮点·正向"],
         "left": {"remark": "标题层级、表格、勾选清单挺统一，公式单独居中。", "tags": []},
         "right": {"remark": "开头一个引用块把用途、时长、版权提示说清了。", "tags": []}},
    ],
}

EXPECTED_IN_CARD_DIRTY4 = {"REMARK_OTHER_SIDE_ONLY", "TIE_BUDGET"}

# 答题卡反例：六个维度里五个判「跳过」
CARD_DIRTY5 = {
    "question": "答题卡反例（几乎全部跳过）",
    "battleId": "b-6",
    "left": "模型 1",
    "right": "模型 2",
    "dims": [
        {"name": "综合满意度", "choice": "左边好",
         "remark": "左边按 SKU 给出周转天数与补货优先级，右边只汇总了库存金额。"},
        {"name": "指令理解与遵循", "choice": "跳过",
         "options": ["明确要求遗漏"],
         "left": {"remark": "题目只要一张表，指令维度两边无从比较。", "tags": []},
         "right": {"remark": "题目只要一张表，指令维度两边无从比较。", "tags": []}},
        {"name": "材料忠实与事实错误", "choice": "跳过",
         "options": ["关键材料遗漏"],
         "left": {"remark": "材料里没有可核对的数值，事实维度不适用。", "tags": []},
         "right": {"remark": "材料里没有可核对的数值，事实维度不适用。", "tags": []}},
        {"name": "计算与逻辑", "choice": "跳过",
         "options": ["数据计算错误"],
         "left": {"remark": "题目只做定性描述，不涉及任何计算。", "tags": []},
         "right": {"remark": "题目只做定性描述，不涉及任何计算。", "tags": []}},
        {"name": "专业与价值", "choice": "跳过",
         "options": ["落地实用亮点·正向"],
         "left": {"remark": "评分口径由出题方给定，两边都是照抄。", "tags": []},
         "right": {"remark": "评分口径由出题方给定，两边都是照抄。", "tags": []}},
        {"name": "信息呈现", "choice": "跳过",
         "options": ["呈现清晰亮点·正向"],
         "left": {"remark": "产物是一段纯文本，没有排版维度可评。", "tags": []},
         "right": {"remark": "产物是一段纯文本，没有排版维度可评。", "tags": []}},
        {"name": "视觉美感", "choice": "左边好",
         "options": ["版式设计亮点·正向"],
         "left": {"remark": "标题层级、表格、勾选清单挺统一，公式单独居中。", "tags": []},
         "right": {"remark": "配色只有两种灰，重点行没加粗，读者得逐行找。", "tags": []}},
    ],
}

EXPECTED_IN_CARD_DIRTY5 = {"TIE_BUDGET"}


# ── 答题卡逐条规则的用例 ──────────────────────────────────────────────────────
#
# 答题卡模式与报告模式共用同一套规则，所以每条核心规则在答题卡里也要能拦住。
# 下面每条规则各有一个坏例子（会报错或报警告）和一个好例子（能通过）。
# 用一个 builder 拼出来，改动时不用手写七份重复的维度。

def card_of(question, dims):
    return {"question": question, "battleId": "b-x", "left": "模型 1",
            "right": "模型 2", "dims": dims}


def card_dim(name, choice, options, left_remark, left_tags, right_remark, right_tags):
    return {"name": name, "choice": choice, "options": list(options),
            "left": {"remark": left_remark, "tags": list(left_tags)},
            "right": {"remark": right_remark, "tags": list(right_tags)}}


# 七个维度的默认选项表（照抄平台原文，见 references/platform-workflow.md 第六节）
OPTS_D1 = ["目标或约束违背", "明确要求遗漏"]
OPTS_D2 = ["材料理解错误或幻觉", "关键材料遗漏", "外部事实错误"]
OPTS_D3 = ["数据计算错误", "产物自相矛盾"]
OPTS_D4 = ["专业方法使用不佳·负向", "证据不足/过度断言·负向", "结论建议价值不佳·负向",
           "专业权威亮点·正向", "洞察深入亮点·正向", "落地实用亮点·正向"]
OPTS_D5 = ["信息组织呈现不佳·负向", "表述不清或冗余·负向", "呈现清晰亮点·正向"]
OPTS_D6 = ["排版布局不佳·负向", "风格色彩不佳·负向", "版式设计亮点·正向",
           "风格适配亮点·正向", "素材契合亮点·正向"]

# 一份七维都合规的答题卡骨架：各维的具体内容由用例覆盖。
# 非结论选项只有 D2 一个（上限 1 个），其余六维都分出了高下。
def card_base(question, d1=None, d2=None, d3=None, d4=None, d5=None, d6=None,
              overall="左边好", overall_remark="左边按 SKU 给出周转天数与补货优先级，采购可以直接照着做。"):
    def pick(over, name):
        return over if over is not None else name
    return card_of(question, [
        {"name": "综合满意度", "choice": overall, "remark": overall_remark},
        pick(d1, card_dim("指令理解与遵循", "左边好", OPTS_D1,
                          "题目要求的按仓库拆分也做了，四个仓各一张表。", [],
                          "只有全国汇总，缺题目点名要的按仓库拆分。", ["明确要求遗漏"])),
        pick(d2, card_dim("材料忠实与事实错误", "都坏", OPTS_D2,
                          "材料里的退货率列没用上，结论也没提。", ["关键材料遗漏"],
                          "促销标记那一列也没用上，结论里同样没提。", ["关键材料遗漏"])),
        pick(d3, card_dim("计算与逻辑", "左边好", OPTS_D3,
                          "周转天数用日均销量口径，与表头写的一致。", [],
                          "周转天数用期末库存除以月销量，量纲不对。", ["数据计算错误"])),
        pick(d4, card_dim("专业与价值", "左边好", OPTS_D4,
                          "给了 20 个 SKU 的优先级和本周调拨安排。", ["落地实用亮点·正向"],
                          "三种排期方案和成本区间列了，没说该选哪一种，采购看完还得自己挑。",
                          ["结论建议价值不佳·负向"])),
        pick(d5, card_dim("信息呈现", "左边好", OPTS_D5,
                          "四张表按仓库分列，表头统一，重点行加粗。", ["呈现清晰亮点·正向"],
                          "金额与周转天数混在同一列，读者得自己拆。", ["信息组织呈现不佳·负向"])),
        pick(d6, card_dim("视觉美感", "左边好", OPTS_D6,
                          "标题层级、表格、勾选清单挺统一，公式单独居中。", ["版式设计亮点·正向"],
                          "第 3 页的表格列宽被数字撑开，行高比别页多出一截。", ["排版布局不佳·负向"])),
    ])


# 规则一：胜方不挂负向标签、败方不挂正向标签
CARD_BAD_WINNER_LABEL = card_base(
    "答题卡（胜方挂了负向标签）",
    d1=card_dim("指令理解与遵循", "左边好", OPTS_D1,
                "题目要求的按仓库拆分也做了，四个仓各一张表。", ["明确要求遗漏"],
                "只有全国汇总，缺题目点名要的按仓库拆分。", []))
CARD_BAD_LOSER_LABEL = card_base(
    "答题卡（败方挂了正向标签）",
    d4=card_dim("专业与价值", "左边好", OPTS_D4,
                "给了 20 个 SKU 的优先级和本周调拨安排。", ["落地实用亮点·正向"],
                "只列了三种排期方案和对应的成本区间，没说该选哪个。", ["落地实用亮点·正向"]))

# 规则二：平局两行都要有标签和备注；
# 有正向标签的维度（D4–D6）两行都必须有标签，
# 只有负向标签的维度（D1–D3）两行都没标签时给警告，不报错。
CARD_BAD_TIE_NO_LABEL = card_base(
    "答题卡（有正向标签的维度判平局但一边没挂标签）",
    d4=card_dim("专业与价值", "都好", OPTS_D4,
                "给了 20 个 SKU 的优先级和本周调拨安排。", ["落地实用亮点·正向"],
                "只列了三种排期方案和对应的成本区间，没说该选哪个。", []))
CARD_TIE_ONLY_NEGATIVE = card_base(
    "答题卡（只有负向标签的维度判平局且两边都没挂标签）",
    d2=card_dim("材料忠实与事实错误", "都好", OPTS_D2,
                "材料里的退货率列没用上，结论也没提。", [],
                "促销标记那一列也没用上，结论里同样没提。", []))

# 规则三：非平局至少一方有标签并写了备注
# （这一维有正向标签，两边都没挂标签就没有任何依据可查）
CARD_BAD_NO_EVIDENCE = card_base(
    "答题卡（非平局但两边都没挂标签）",
    d4=card_dim("专业与价值", "左边好", OPTS_D4,
                "给了 20 个 SKU 的优先级和本周调拨安排。", [],
                "只列了三种排期方案和对应的成本区间，没说该选哪个。", []))

# 规则四：同一侧同一维度不同时挂负向和正向标签
CARD_BAD_MIXED_POLARITY = card_base(
    "答题卡（同一侧同时挂负向和正向标签）",
    d4=card_dim("专业与价值", "都好", OPTS_D4,
                "给了 20 个 SKU 的优先级和本周调拨安排。",
                ["落地实用亮点·正向", "结论建议价值不佳·负向"],
                "给了三种排期方案和对应的成本区间。", ["落地实用亮点·正向"]))

# 规则五：每条备注都要过文风检查（空话词、§ 指代、翻案腔等）
CARD_BAD_REMARK_VAGUE = card_base(
    "答题卡（备注只写空话）",
    d1=card_dim("指令理解与遵循", "左边好", OPTS_D1,
                "这一段写得更专业，读起来更清晰。", [],
                "只有全国汇总，缺题目点名要的按仓库拆分。", ["明确要求遗漏"]))
CARD_BAD_REMARK_SECTION = card_base(
    "答题卡（备注用章节号指代位置）",
    d1=card_dim("指令理解与遵循", "左边好", OPTS_D1,
                "§6.4 这一段按仓库拆了表，四个仓各一张。", [],
                "只有全国汇总，缺题目点名要的按仓库拆分。", ["明确要求遗漏"]))

# 上面对应的正例：七维都合规，0 错 0 警
CARD_GOOD = card_base("答题卡正例")

# 逐条规则的正例（各条规则的坏例子只坏在这一条上，其余维度都合规）
CARD_RULE_GOOD = {
    "WINNER_NEGATIVE": CARD_GOOD,
    "LOSER_POSITIVE": CARD_GOOD,
    "TIE_NEEDS_LABELS": CARD_GOOD,
    "NO_EVIDENCE": CARD_GOOD,
    "MIXED_POLARITY_LABELS": CARD_GOOD,
    "VAGUE": CARD_GOOD,
    "SECTION_REF": CARD_GOOD,
}

# 逐条规则的坏例子 → 应当命中的错误码
CARD_RULE_BAD = {
    "WINNER_NEGATIVE": (CARD_BAD_WINNER_LABEL, "WINNER_NEGATIVE"),
    "LOSER_POSITIVE": (CARD_BAD_LOSER_LABEL, "LOSER_POSITIVE"),
    "TIE_NEEDS_LABELS": (CARD_BAD_TIE_NO_LABEL, "TIE_NEEDS_LABELS"),
    "NO_EVIDENCE": (CARD_BAD_NO_EVIDENCE, "NO_EVIDENCE"),
    "MIXED_POLARITY_LABELS": (CARD_BAD_MIXED_POLARITY, "MIXED_POLARITY_LABELS"),
    "VAGUE": (CARD_BAD_REMARK_VAGUE, "VAGUE"),
    "SECTION_REF": (CARD_BAD_REMARK_SECTION, "SECTION_REF"),
}

# 只有负向标签的维度判平局、两边都没挂标签：给警告，不报错
EXPECTED_WARN_ONLY = {"NO_POSITIVE_LABEL"}


# ── tests/fixture 下的新规则用例 ──────────────────────────────────────────────
#
# 新规则的四种情形各有一个夹具，报告模式与答题卡模式各一份：
#   1 个非结论 → 通过；2 个非结论 → 报错；
#   只有负向标签的维度非平局且两边没挂标签 → 通过；有正向标签的维度非平局且两边没挂标签 → 报错。
FIXTURE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "tests", "fixture")

# (夹具名, 模式, 期望的错误码集合；空集合表示期望 0 错)
FIXTURE_CASES = (
    ("tie-budget-ok.md", "report", set()),
    ("tie-budget-over.md", "report", {"TIE_BUDGET"}),
    ("no-label-non-tie.md", "report", set()),
    ("no-label-missing-evidence.md", "report", {"NO_EVIDENCE"}),
    ("card-tie-budget-ok.json", "card", set()),
    ("card-tie-budget-over.json", "card", {"TIE_BUDGET"}),
    ("card-no-label-non-tie.json", "card", set()),
    ("card-no-label-missing-evidence.json", "card", {"NO_EVIDENCE"}),
)


def load_fixture(name):
    """读 tests/fixture 下的夹具；文件不在（安装副本里被裁掉）就返回 None。"""
    path = os.path.join(FIXTURE_DIR, name)
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8-sig") as fh:
        return fh.read()


def check_fixture(name, mode):
    """按模式检查一个夹具，返回 findings。"""
    raw = load_fixture(name)
    if raw is None:
        return None
    if mode == "card":
        return check_card(json.loads(raw))
    return check(raw)[1]


# 正例各自允许出现的警告：默认一条警告都不该有。
POSITIVE_EXPECTED = {
    "正例": set(),
    "正例（新形态）": set(),
    "正例（判断标准）": set(),
    "正例（自查六条）": set(),
}


def selftest():
    ok = True

    for label, sample in (("正例", CLEAN), ("正例（新形态）", CLEAN2), ("正例（判断标准）", CLEAN3),
                          ("正例（自查六条）", CLEAN4)):
        _qs, findings = check(sample)
        errors = [f for f in findings if f.level == "ERROR"]
        warns = [f for f in findings if f.level == "WARN"]
        expected = POSITIVE_EXPECTED.get(label, set())
        if errors:
            ok = False
            print("自检失败：%s不应有 ERROR，实际：" % label)
            for f in errors:
                print("  %s: %s" % (f.code, f.msg))
        got = {f.code for f in warns}
        extra = sorted(got - expected)
        if extra:
            ok = False
            print("自检失败：%s不该有这些警告，实际：" % label)
            for f in warns:
                print("  %s: %s" % (f.code, f.msg))
        missing_w = sorted(expected - got)
        if missing_w:
            ok = False
            print("自检失败：%s应当出现的警告没出现：%s" % (label, ", ".join(missing_w)))

    _qs, dirty = check(DIRTY)
    codes = {f.code for f in dirty}
    missing = sorted(EXPECTED_IN_DIRTY - codes)
    _qs2, dirty2 = check(DIRTY2)
    codes2 = {f.code for f in dirty2}
    missing2 = sorted(EXPECTED_IN_DIRTY2 - codes2)
    dirty2_errors = [f for f in dirty2 if f.level == "ERROR"]
    _qs3, dirty3 = check(DIRTY3)
    codes3 = {f.code for f in dirty3}
    missing3 = sorted(EXPECTED_IN_DIRTY3 - codes3)
    _qs4, dirty4 = check(DIRTY4)
    codes4 = {f.code for f in dirty4}
    missing4 = sorted(EXPECTED_IN_DIRTY4 - codes4)
    dirty4_errors = [f for f in dirty4 if f.level == "ERROR"]
    _qs5, dirty5 = check(DIRTY5)
    codes5 = {f.code for f in dirty5}
    missing5 = sorted(EXPECTED_IN_DIRTY5 - codes5)
    dirty5_errors = [f for f in dirty5 if f.level == "ERROR"]
    _qs6, no_label_non_tie = check(NO_LABEL_NON_TIE)
    codes6 = {f.code for f in no_label_non_tie}
    missing6 = sorted(EXPECTED_IN_NO_LABEL_NON_TIE - codes6)
    no_label_extra = sorted(codes6 - EXPECTED_IN_NO_LABEL_NON_TIE)
    no_label_errors = [f for f in no_label_non_tie if f.level == "ERROR"]
    _qs7, dirty6 = check(DIRTY6)
    codes7 = {f.code for f in dirty6}
    missing7 = sorted(EXPECTED_IN_DIRTY6 - codes7)

    card_clean = check_card(CARD_CLEAN)
    card_clean_errors = [f for f in card_clean if f.level == "ERROR"]
    card_clean_warns = [f for f in card_clean if f.level == "WARN"]
    card_dirty = check_card(CARD_DIRTY)
    card_codes = {f.code for f in card_dirty}
    card_missing = sorted(EXPECTED_IN_CARD_DIRTY - card_codes)
    card_dirty2 = check_card(CARD_DIRTY2)
    card_codes2 = {f.code for f in card_dirty2}
    card_missing2 = sorted(EXPECTED_IN_CARD_DIRTY2 - card_codes2)
    card_dirty2_errors = [f for f in card_dirty2 if f.level == "ERROR"]
    card_dirty3 = check_card(CARD_DIRTY3)
    card_codes3 = {f.code for f in card_dirty3}
    card_missing3 = sorted(EXPECTED_IN_CARD_DIRTY3 - card_codes3)
    card_dirty3_errors = [f for f in card_dirty3 if f.level == "ERROR"]
    card_dirty4 = check_card(CARD_DIRTY4)
    card_codes4 = {f.code for f in card_dirty4}
    card_missing4 = sorted(EXPECTED_IN_CARD_DIRTY4 - card_codes4)
    card_dirty5 = check_card(CARD_DIRTY5)
    card_codes5 = {f.code for f in card_dirty5}
    card_missing5 = sorted(EXPECTED_IN_CARD_DIRTY5 - card_codes5)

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
    if missing3:
        ok = False
        print("自检失败：去 AI 味反例应命中这些错误码却没命中：%s" % ", ".join(missing3))
    if missing4 or dirty4_errors:
        ok = False
        print("自检失败：整体与硬维度打架的反例应命中 HARD_DIM_VS_OVERALL 且不该有 ERROR：")
        for f in dirty4_errors:
            print("  %s: %s" % (f.code, f.msg))
    if missing5 or dirty5_errors:
        ok = False
        print("自检失败：整体与多数维度打架的反例应命中 OVERALL_VS_MAJORITY 且不该有 ERROR：")
        for f in dirty5_errors:
            print("  %s: %s" % (f.code, f.msg))
    if missing6 or no_label_extra or no_label_errors:
        ok = False
        print("自检失败：只有负向标签的维度判一边好、两边都不挂标签的正例不该报错也不该报警告：")
        if missing6:
            print("  缺错误码：%s" % ", ".join(missing6))
        if no_label_extra:
            print("  多出的错误码：%s" % ", ".join(no_label_extra))
        for f in no_label_errors:
            print("  %s: %s" % (f.code, f.msg))
    if missing7:
        ok = False
        print("自检失败：平台自查六条的反例应命中这些错误码却没命中：%s" % ", ".join(missing7))
    if card_clean_errors or card_clean_warns:
        ok = False
        print("自检失败：答题卡正例不该有错也不该有警：")
        for f in card_clean_errors + card_clean_warns:
            print("  %s: %s" % (f.code, f.msg))
    if card_missing:
        ok = False
        print("自检失败：答题卡反例应命中这些错误码却没命中：%s" % ", ".join(card_missing))
    if card_missing2 or card_dirty2_errors:
        ok = False
        print("自检失败：答题卡整体与多数维度打架的反例应命中 OVERALL_VS_MAJORITY 且不该有 ERROR：")
        for f in card_dirty2_errors:
            print("  %s: %s" % (f.code, f.msg))
    if card_missing3 or card_dirty3_errors:
        ok = False
        print("自检失败：答题卡整体与硬维度打架的反例应命中 HARD_DIM_VS_OVERALL 且不该有 ERROR：")
        for f in card_dirty3_errors:
            print("  %s: %s" % (f.code, f.msg))
    if card_missing4:
        ok = False
        print("自检失败：答题卡填错框与平局过半的反例应命中这些错误码却没命中：%s" % ", ".join(card_missing4))
    if card_missing5:
        ok = False
        print("自检失败：答题卡几乎全部跳过的反例应命中这些错误码却没命中：%s" % ", ".join(card_missing5))

    # 逐条规则：答题卡模式也必须拦得住，每条各一个坏例子与一个好例子
    card_rule_bad_codes = {}
    for rule, (bad_card, code) in sorted(CARD_RULE_BAD.items()):
        found = {f.code for f in check_card(bad_card)}
        card_rule_bad_codes[rule] = found
        if code not in found:
            ok = False
            print("自检失败：答题卡模式的「%s」规则应报错却没报（错误码 %s）" % (rule, code))
    for rule, good_card in sorted(CARD_RULE_GOOD.items()):
        bad = [f for f in check_card(good_card) if f.level == "ERROR"]
        if bad:
            ok = False
            print("自检失败：答题卡模式的「%s」规则不该误伤正例，实际：" % rule)
            for f in bad:
                print("  %s: %s" % (f.code, f.msg))

    # 只有负向标签的维度判平局且两边都没挂标签：只给警告，不报错
    tie_neg = check_card(CARD_TIE_ONLY_NEGATIVE)
    tie_neg_codes = {f.code for f in tie_neg}
    tie_neg_errors = [f for f in tie_neg if f.level == "ERROR"]
    if tie_neg_errors:
        ok = False
        print("自检失败：只有负向标签的维度判平局、两边都没挂标签时不该报错：")
        for f in tie_neg_errors:
            print("  %s: %s" % (f.code, f.msg))
    if not EXPECTED_WARN_ONLY <= tie_neg_codes:
        ok = False
        print("自检失败：只有负向标签的维度判平局、两边都没挂标签时应当给出警告：%s"
              % ", ".join(sorted(EXPECTED_WARN_ONLY - tie_neg_codes)))

    # tests/fixture 下的新规则用例：1 个非结论通过、2 个非结论报错、
    # 只有负向标签的维度非平局无标签通过、有正向标签的维度非平局无标签报错
    for name, mode, expected in FIXTURE_CASES:
        findings = check_fixture(name, mode)
        if findings is None:
            continue
        err_codes = {f.code for f in findings if f.level == "ERROR"}
        if expected:
            missing = sorted(expected - err_codes)
            if missing:
                ok = False
                print("自检失败：夹具 %s 应当报错 %s，实际错误码：%s"
                      % (name, ", ".join(expected), ", ".join(sorted(err_codes)) or "（无）"))
        else:
            if err_codes:
                ok = False
                print("自检失败：夹具 %s 不该有 ERROR，实际：" % name)
                for f in findings:
                    if f.level == "ERROR":
                        print("  %s: %s" % (f.code, f.msg))

    if ok:
        print("自检通过：正例 0 错 0 警（四种 D0 形态）；反例命中 %d 类错误（%s）；"
              "新规则反例命中 %d 类（%s）；去 AI 味反例命中 %d 类（%s）；"
              "判断标准反例命中 %d 类（%s）与 %d 类（%s）；"
              "只有负向标签的维度非平局无标签的正例 0 错 0 警（%d 类警告：%s）；"
              "自查六条反例命中 %d 类（%s）；"
              "答题卡正例 0 错 0 警，反例命中 %d 类（%s）、%d 类（%s）与 %d 类（%s）；"
              "答题卡逐条规则 %d 条各拦得住、正例不误伤；"
              "tests/fixture 新规则用例 %d 份各符合预期（非结论选项 1 个通过、2 个报错、"
              "D1–D3 无标签通过、D4–D6 无标签报错）"
              % (len(codes), ", ".join(sorted(codes)),
                 len(codes2), ", ".join(sorted(codes2)),
                 len(codes3), ", ".join(sorted(codes3)),
                 len(codes4), ", ".join(sorted(codes4)),
                 len(codes5), ", ".join(sorted(codes5)),
                 len(codes6), ", ".join(sorted(codes6)),
                 len(codes7), ", ".join(sorted(codes7)),
                 len(card_codes), ", ".join(sorted(card_codes)),
                 len(card_codes4), ", ".join(sorted(card_codes4)),
                 len(card_codes5), ", ".join(sorted(card_codes5)),
                 len(CARD_RULE_BAD), len(FIXTURE_CASES)))
    return 0 if ok else 1


# ── 入口 ──────────────────────────────────────────────────────────────────────

def run_cards(paths):
    total_err = total_warn = 0
    for path in paths:
        if not os.path.exists(path):
            print("ERROR: %s:0: 文件不存在" % path)
            total_err += 1
            continue
        with open(path, encoding="utf-8-sig") as fh:
            try:
                data = json.load(fh)
            except Exception as exc:
                print("ERROR: %s:0: JSON 解析失败: %s" % (path, exc))
                total_err += 1
                continue
        findings = check_card(data)
        for f in findings:
            print("%s: %s:%d: %s" % (f.level, path, f.line, f.msg))
        errs = sum(1 for f in findings if f.level == "ERROR")
        warns = len(findings) - errs
        total_err += errs
        total_warn += warns
        print("小结：%s —— %s" % (data.get("question") or path, format_counts(card_counts(data))))
        print("%s：%d 个维度，%d 错 %d 警" % (path, len(data.get("dims") or []), errs, warns))
    print("合计检查 %d 份答题卡：%d 错 %d 警" % (len(paths), total_err, total_warn))
    if total_err:
        print("有 ERROR：先修完再交付。WARN 逐条说明原因。")
    return 1 if total_err else 0


def main(argv):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    if "--selftest" in argv:
        return selftest()

    if "--card" in argv:
        i = argv.index("--card")
        card_paths = [a for a in argv[i + 1:] if not a.startswith("-")]
        if not card_paths:
            print("用法：python scripts/check_remarks.py --card <card.json>")
            return 2
        return run_cards(card_paths)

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
        for q in questions:
            print("小结：%s —— %s" % (q.name, format_counts(question_counts(q))))
        print("%s：%d 题、%d 个维度，%d 错 %d 警" % (path, len(questions),
                                                 sum(len(q.dims) for q in questions), errs, warns))

    print("合计检查 %d 题、%d 个维度：%d 错 %d 警" % (total_q, total_d, total_err, total_warn))
    if total_err:
        print("有 ERROR：先修完再交付。WARN 逐条说明原因。")
    return 1 if total_err else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
