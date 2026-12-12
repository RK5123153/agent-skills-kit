#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""对齐产物（任务书 / 迭代方案）结构自检。

用法:
    python check_brief.py <对齐产物.md> [更多文件.md ...]

检查项:
  B1  八个必需小节齐全：目标 / 项目背景 / 现状 / 范围 / 验收标准 / 约束 / 执行方式 / 交付说明
  B2  「范围」小节同时有「必须完成」与「明确排除」，且各自非空
  B3  「验收标准」小节至少一条可验证条目
  B4  「待确认问题」存在时不能是散文（应为表格或列表；写「无」也算通过）
  B5  「提交计划」存在时，每个提交块都要有「验收标准」与「回滚方式」
  B6  代码围栏外没有残留的中文尖括号占位符（模板没填完）
  B7  代码围栏外没有 TODO / 待补 / 待填写 / XXX 残留
  B8  「执行方式」包含「先只读不改」或「先出方案」
  B9  「交付说明」包含「验证」
  B10 「现状」记录了与需求描述不一致之处（没有就写「无」）

B1、B2、B3、B5、B6 是错误；B4、B7、B8、B9、B10 是警告。

豁免: 文件里出现 <!-- check-brief: template --> 时跳过 B6 与 B7（模板本身必然带占位符）。

只依赖标准库。退出码: 0 = 无错误（可能有警告）, 1 = 有错误, 2 = 用法错误。
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

TEMPLATE_MARK = "<!-- check-brief: template -->"

REQUIRED_SECTIONS = [
    "目标",
    "项目背景",
    "现状",
    "范围",
    "验收标准",
    "约束",
    "执行方式",
    "交付说明",
]

FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*$")
LIST_RE = re.compile(r"^\s*(?:[-*+]\s+|\d+[.)]\s+)\S")
TABLE_RE = re.compile(r"^\s*\|")
PLACEHOLDER_RE = re.compile(r"<[^<>\n]*[\u4e00-\u9fff][^<>\n]*>")
LEFTOVER_RE = re.compile(r"TODO|待补|待填写|XXX")
NUM_PREFIX_RE = re.compile(r"^\s*(?:\d+\s*[.、)]|[一二三四五六七八九十百]+\s*[.、)])\s*")
EMPTY_MARKERS = {"无", "none", "n/a", "na", "不适用", "暂无"}
DISCREPANCY_WORDS = ("不一致", "不符", "差异", "冲突")

errors: list[str] = []
warnings: list[str] = []


def err(code: str, message: str) -> None:
    errors.append(f"[{code}] {message}")


def warn(code: str, message: str) -> None:
    warnings.append(f"[{code}] {message}")


def normalize(text: str) -> str:
    """去掉编号前缀、反引号、HTML 标签与空白，用于比对标题。"""
    cleaned = re.sub(r"<[^>]+>", "", text)
    cleaned = cleaned.replace("`", "")
    cleaned = NUM_PREFIX_RE.sub("", cleaned)
    return re.sub(r"\s+", "", cleaned).strip()


def parse(text: str):
    """返回 (可见行 [(行号, 内容)], 标题 {行号: (层级, 文本)})，代码围栏内的内容不参与检查。"""
    visible: list[tuple[int, str]] = []
    headings: dict[int, tuple[int, str]] = {}
    in_fence = False
    for idx, raw in enumerate(text.splitlines(), start=1):
        line = raw.rstrip("\r")
        if FENCE_RE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        visible.append((idx, line))
        match = HEADING_RE.match(line)
        if match:
            headings[idx] = (len(match.group(1)), match.group(2))
    return visible, headings


def _scan_section(visible, headings, keyword, exact):
    """扫描第一个命中 keyword 的小节，返回 (行号, 层级, 标题, 正文行) 或 None。"""
    for pos, (lineno, _line) in enumerate(visible):
        heading = headings.get(lineno)
        if not heading:
            continue
        level, text = heading
        normalized = normalize(text)
        if exact and normalized != keyword:
            continue
        if not exact and keyword not in normalized:
            continue
        body: list[tuple[int, str]] = []
        for body_lineno, body_line in visible[pos + 1:]:
            nested = headings.get(body_lineno)
            if nested and nested[0] <= level:
                break
            body.append((body_lineno, body_line))
        return lineno, level, text, body
    return None


def find_section(visible, headings, keyword):
    """找小节：优先标题与 keyword 完全相等，其次才是包含关系（避免「改动范围」冒充「范围」）。"""
    return _scan_section(visible, headings, keyword, True) or _scan_section(
        visible, headings, keyword, False
    )


def body_lines(section) -> list[str]:
    return [line for _lineno, line in section[3]]


def body_text(section) -> str:
    return "\n".join(body_lines(section))


def is_empty_marker(section) -> bool:
    joined = normalize(body_text(section))
    return joined in EMPTY_MARKERS


def check_required_sections(visible, headings) -> None:
    for keyword in REQUIRED_SECTIONS:
        if find_section(visible, headings, keyword) is None:
            err("B1", f"缺少必需小节「{keyword}」")


def check_scope(visible, headings) -> None:
    section = find_section(visible, headings, "范围")
    if section is None:
        return
    lines = body_lines(section)
    must = next((i for i, line in enumerate(lines) if "必须完成" in line), None)
    exclude = next((i for i, line in enumerate(lines) if "明确排除" in line), None)
    if must is None:
        err("B2", "「范围」小节缺少「必须完成」")
    if exclude is None:
        err("B2", "「范围」小节缺少「明确排除」")
    if must is None or exclude is None:
        return
    first, second = (must, exclude) if must < exclude else (exclude, must)
    if not any(line.strip() for line in lines[first + 1:second]):
        err("B2", f"「{lines[first].strip()}」下面是空的")
    if not any(line.strip() for line in lines[second + 1:]):
        err("B2", f"「{lines[second].strip()}」下面是空的")


def check_acceptance(visible, headings) -> None:
    section = find_section(visible, headings, "验收标准")
    if section is None:
        return
    if not any(LIST_RE.match(line) or TABLE_RE.match(line) for line in body_lines(section)):
        err("B3", "「验收标准」小节没有可逐条验证的条目（需要列表项或表格行）")


def check_current_state(visible, headings) -> None:
    section = find_section(visible, headings, "现状")
    if section is None:
        return
    joined = body_text(section)
    if not any(word in joined for word in DISCREPANCY_WORDS):
        warn("B10", "「现状」没有记录与需求描述不一致之处；调研发现差异时必须写出来，没有就写「无」")


def check_open_questions(visible, headings) -> None:
    section = find_section(visible, headings, "待确认问题")
    if section is None:
        return
    lines = body_lines(section)
    if not any(line.strip() for line in lines):
        warn("B4", "「待确认问题」小节是空的；没有问题时写「无」")
        return
    if is_empty_marker(section):
        return
    if not any(TABLE_RE.match(line) or LIST_RE.match(line) for line in lines):
        warn("B4", "「待确认问题」应写成表格或列表，每条带选项、推荐与后果")


def check_batch_plan(visible, headings) -> None:
    section = find_section(visible, headings, "提交计划")
    if section is None or is_empty_marker(section):
        return
    _lineno, level, _text, body = section
    blocks: list[tuple[int, list[str]]] = []
    for body_lineno, body_line in body:
        nested = headings.get(body_lineno)
        if nested and nested[0] > level:
            blocks.append((body_lineno, []))
            continue
        if blocks:
            blocks[-1][1].append(body_line)
    if not blocks:
        warn("B5", "「提交计划」没有按提交拆块；每个提交需要主题、改动范围、验收标准、回滚方式")
        return
    for block_lineno, block_lines in blocks:
        joined = "\n".join(block_lines)
        if "验收" not in joined:
            err("B5", f"第 {block_lineno} 行的提交块缺少「验收标准」")
        if "回滚" not in joined:
            err("B5", f"第 {block_lineno} 行的提交块缺少「回滚方式」")


def check_placeholders(visible, text: str) -> None:
    if TEMPLATE_MARK in text:
        return
    for lineno, line in visible:
        match = PLACEHOLDER_RE.search(line)
        if match:
            err("B6", f"第 {lineno} 行残留未填的占位符：{match.group(0)}")


def check_leftovers(visible, text: str) -> None:
    if TEMPLATE_MARK in text:
        return
    for lineno, line in visible:
        match = LEFTOVER_RE.search(line)
        if match:
            warn("B7", f"第 {lineno} 行残留「{match.group(0)}」，确认是否已完成")


def check_execution(visible, headings) -> None:
    section = find_section(visible, headings, "执行方式")
    if section is None:
        return
    joined = body_text(section)
    if "先只读不改" not in joined and "先出方案" not in joined:
        warn("B8", "「执行方式」没有要求先只读调研、先出方案再动手")


def check_handover(visible, headings) -> None:
    section = find_section(visible, headings, "交付说明")
    if section is None:
        return
    if "验证" not in body_text(section):
        warn("B9", "「交付说明」没有要求贴出验证方式与真实结果")


def check_file(path: Path) -> tuple[int, int]:
    """检查一个文件，返回 (错误数, 警告数)。"""
    errors.clear()
    warnings.clear()
    try:
        text = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        text = path.read_text(encoding="gbk", errors="replace")
    except OSError as exc:
        print(f"✗ 读取失败：{path}（{exc}）")
        return 1, 0

    visible, headings = parse(text)
    check_required_sections(visible, headings)
    check_scope(visible, headings)
    check_acceptance(visible, headings)
    check_open_questions(visible, headings)
    check_batch_plan(visible, headings)
    check_placeholders(visible, text)
    check_leftovers(visible, text)
    check_execution(visible, headings)
    check_handover(visible, headings)
    check_current_state(visible, headings)

    print("=" * 78)
    print(f"{path}  —— 错误 {len(errors)}，警告 {len(warnings)}")
    print("=" * 78)
    for message in warnings:
        print(f"⚠ {message}")
    for message in errors:
        print(f"✗ {message}")
    if not errors and not warnings:
        print("  通过：未发现问题")
    return len(errors), len(warnings)


def main() -> int:
    parser = argparse.ArgumentParser(description="对齐产物结构自检")
    parser.add_argument("files", nargs="+", help="待检查的对齐产物 Markdown 文件")
    args = parser.parse_args()

    paths = [Path(name) for name in args.files]
    missing = [str(p) for p in paths if not p.is_file()]
    if missing:
        print(f"找不到文件：{'、'.join(missing)}", file=sys.stderr)
        return 2

    total_errors = 0
    total_warnings = 0
    for path in paths:
        file_errors, file_warnings = check_file(path)
        total_errors += file_errors
        total_warnings += file_warnings

    print("-" * 78)
    print(f"合计：错误 {total_errors}，警告 {total_warnings}")
    return 1 if total_errors else 0


if __name__ == "__main__":
    # Windows 控制台默认 GBK，✓/✗/⚠ 这些符号编码不了会直接抛 UnicodeEncodeError。
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass
    raise SystemExit(main())
