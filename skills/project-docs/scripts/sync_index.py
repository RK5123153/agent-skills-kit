#!/usr/bin/env python3
"""从磁盘事实重生成 docs/README.md 的文件索引表。

索引表是「手抄索引必然腐烂」的解药：这张表的每一行都来自磁盘，
不依赖任何人记得同步。

用法：
    python sync_index.py <项目根>

行为：
- 扫描 docs/ 下所有 .md（跳过 README.md 本身、generated/ 与 _ 开头的目录）；
- 按路径排序（目录在前，同层按名称）；
- 读每份文档第一行的 <!-- summary: ... -->；
- 重写 docs/README.md 里 index:start / index:end 之间的表格；
- 缺 summary 的文档在表格里留空并打印警告（不静默跳过——那会让人以为它不存在）。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

SUMMARY_RE = re.compile(r"^<!--\s*summary:\s*(.+?)\s*-->$")
# 参与索引的文档扩展名。.md 从首行注释读摘要，.json/.yaml 从顶层 summary 字段读。
INDEXED_SUFFIXES = {".md", ".json", ".yaml", ".yml"}
INDEX_START = "<!-- index:start -->"
INDEX_END = "<!-- index:end -->"

HEADER = "| 文件 | 内容 |\n| --- | --- |"


def iter_doc_paths(docs_dir: Path) -> list[Path]:
    """列出参与索引的文档，按路径排序。"""
    found: list[Path] = []
    for path in docs_dir.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in INDEXED_SUFFIXES:
            continue
        rel = path.relative_to(docs_dir)
        parts = rel.parts
        if rel.name == "README.md" and len(parts) == 1:
            continue  # docs/README.md 是索引本身，不列自己
        # generated/ 是产物目录，_ 开头是约定上的私有目录
        if any(part == "generated" or part.startswith("_") for part in parts):
            continue
        found.append(path)
    return sorted(found, key=lambda p: p.relative_to(docs_dir).as_posix())


def read_summary(path: Path) -> str:
    """读文档的摘要；没有则返回空串。

    - Markdown：首行的 <!-- summary: ... --> 注释
    - JSON/YAML：顶层的 summary 字段
    """
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return ""
    if path.suffix.lower() in {".json", ".yaml", ".yml"}:
        try:
            data = json.loads(text)
        except (ValueError, TypeError):
            return ""
        summary = data.get("summary") if isinstance(data, dict) else None
        return summary.strip() if isinstance(summary, str) else ""
    for line in text.splitlines()[:5]:
        match = SUMMARY_RE.match(line.strip())
        if match:
            return match.group(1).strip()
    return ""


def build_table(docs_dir: Path) -> tuple[str, list[str]]:
    """生成索引表文本；同时返回缺 summary 的文档列表。"""
    lines = [HEADER]
    missing: list[str] = []
    for path in iter_doc_paths(docs_dir):
        rel = path.relative_to(docs_dir).as_posix()
        summary = read_summary(path)
        if not summary:
            missing.append(rel)
        lines.append(f"| [{rel}]({rel}) | {summary} |")
    return "\n".join(lines), missing


def splice_index(text: str, table: str) -> str:
    """把索引表替换进 index:start / index:end 之间。"""
    start = text.find(INDEX_START)
    end = text.find(INDEX_END)
    if start < 0 or end < 0 or end < start:
        raise SystemExit(
            "docs/README.md 里找不到 index:start / index:end 标记，"
            "无法定位索引表。请确认用的是本技能约定的索引格式。"
        )
    head = text[: start + len(INDEX_START)]
    tail = text[end:]
    return f"{head}\n{table}\n{tail}"


def main() -> int:
    parser = argparse.ArgumentParser(description="从磁盘事实重生成 docs/README.md 的索引表")
    parser.add_argument("project", nargs="?", default=".", help="项目根目录（默认当前目录）")
    parser.add_argument("--check", action="store_true", help="只检查不写盘；有差异则退出码非零")
    args = parser.parse_args()

    root = Path(args.project).resolve()
    docs_dir = root / "docs"
    index_path = docs_dir / "README.md"

    if not docs_dir.is_dir():
        print(f"找不到目录：{docs_dir}", file=sys.stderr)
        return 2
    if not index_path.is_file():
        print(f"找不到索引文件：{index_path}", file=sys.stderr)
        return 2

    table, missing = build_table(docs_dir)
    original = index_path.read_text(encoding="utf-8")
    updated = splice_index(original, table)

    for rel in missing:
        print(f"⚠ 缺 summary：{rel}（索引表里留空，请在该文件第一行加 <!-- summary: ... -->）")

    if updated == original:
        print(f"索引表已是最新（{len(table.splitlines()) - 2} 份文档）。")
        return 0

    if args.check:
        print("✗ 索引表与磁盘不一致，请运行 sync_index.py 更新。", file=sys.stderr)
        return 1

    index_path.write_text(updated, encoding="utf-8")
    count = len(table.splitlines()) - 2
    print(f"✓ 已更新 {index_path.relative_to(root)} 的索引表（{count} 份文档）。")
    return 0


if __name__ == "__main__":
    # Windows 控制台默认 GBK，✓/⚠ 这些符号编码不了会直接抛
    # UnicodeEncodeError 把脚本打断。统一按 UTF-8 输出。
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass
    raise SystemExit(main())
