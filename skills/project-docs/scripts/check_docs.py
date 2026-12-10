#!/usr/bin/env python3
"""校验 docs/ 文档体系是否自洽。

用法：
    python check_docs.py <项目根>

检查项：
  C1  docs/ 存在且有 README.md
  C2  索引表里列出的每个文件都存在
  C3  docs/ 下每个 .md 都在索引表里
  C4  每个子目录都在「目录说明」一节里被提到
  C5  每份文档第一行有 <!-- summary: ... -->
  C6  文档里的相对链接指向的文件存在
  C7  相对链接的锚点在目标文件里存在
  C8  生成物的 source-hash 与源文件当前哈希一致
  C9  生成物带「勿手改」标记
  C10 生成物头部有 generated-by 标记

退出码：0 = 无错误（可能有警告）；1 = 有错误；2 = 用法/环境问题。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

SUMMARY_RE = re.compile(r"^<!--\s*summary:\s*(.+?)\s*-->$")
INDEXED_SUFFIXES = {".md", ".json", ".yaml", ".yml"}
INDEX_START = "<!-- index:start -->"
INDEX_END = "<!-- index:end -->"
GENERATED_BY_RE = re.compile(r"<!--\s*generated-by:\s*(.+?)\s*-->")
SOURCES_RE = re.compile(r"<!--\s*sources:\s*(.+?)\s*-->")
SOURCE_HASH_RE = re.compile(r"<!--\s*source-hash:\s*([0-9a-f]+)\s*-->")
LINK_RE = re.compile(r"(?<!!)\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
EXPLICIT_ANCHOR_RE = re.compile(r'<a\s+(?:name|id)="([^"]+)"')
HEADING_RE = re.compile(r"^#{1,6}\s+(.+?)\s*#*\s*$")

# 目录说明这一节的标题（可按项目约定改这里）
DIRECTORY_SECTION = "目录说明"

errors: list[str] = []
warnings: list[str] = []


def err(code: str, message: str) -> None:
    errors.append(f"[{code}] {message}")


def warn(code: str, message: str) -> None:
    warnings.append(f"[{code}] {message}")


def iter_doc_paths(docs_dir: Path) -> list[Path]:
    found: list[Path] = []
    for path in docs_dir.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in INDEXED_SUFFIXES:
            continue
        rel = path.relative_to(docs_dir)
        if rel.name == "README.md" and len(rel.parts) == 1:
            continue
        if any(part == "generated" or part.startswith("_") for part in rel.parts):
            continue
        found.append(path)
    return sorted(found, key=lambda p: p.relative_to(docs_dir).as_posix())


def all_markdown(docs_dir: Path) -> list[Path]:
    return sorted(docs_dir.rglob("*.md"))


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError as exc:
        return f"（读取失败：{exc}）"


def sha16(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def github_slug(title: str) -> str:
    """近似 GitHub 的标题锚点规则：小写、去标点、空格转连字符。"""
    slug = title.strip().lower()
    slug = re.sub(r"[!\"#$%&'()*+,./:;<=>?@\[\\\]^`{|}~]", "", slug)
    slug = re.sub(r"\s+", "-", slug)
    return slug


def anchors_of(text: str) -> set[str]:
    """收集文件里所有可跳转的锚点：显式 <a id> 与标题 slug。"""
    anchors = set(EXPLICIT_ANCHOR_RE.findall(text))
    for line in text.splitlines():
        match = HEADING_RE.match(line)
        if match:
            anchors.add(github_slug(match.group(1)))
    return anchors


def parse_index_table(text: str) -> tuple[list[str], str]:
    """返回 (索引表里列出的相对路径, 索引表原文)。"""
    start = text.find(INDEX_START)
    end = text.find(INDEX_END)
    if start < 0 or end < 0 or end < start:
        return [], ""
    block = text[start:end]
    paths = []
    for match in re.finditer(r"\]\(([^)]+)\)", block):
        target = match.group(1).split("#", 1)[0].strip()
        if target:
            paths.append(target)
    return paths, block


def check_index(root: Path, docs_dir: Path, index_text: str) -> None:
    listed, _ = parse_index_table(index_text)
    if not listed:
        err("C2", "索引表为空或找不到 index:start / index:end 标记")
        return

    for rel in listed:
        if not (docs_dir / rel).is_file():
            err("C2", f"索引表列出的文件不存在：{rel}")

    on_disk = {p.relative_to(docs_dir).as_posix() for p in iter_doc_paths(docs_dir)}
    for rel in sorted(on_disk - set(listed)):
        err("C3", f"磁盘上有文档但索引表里没有：{rel}")


def check_directory_section(docs_dir: Path, index_text: str) -> None:
    """每个子目录都要在「目录说明」一节里被提到。"""
    heading = re.search(rf"^##\s+{re.escape(DIRECTORY_SECTION)}\s*$", index_text, re.M)
    if not heading:
        err("C4", f"索引里找不到「## {DIRECTORY_SECTION}」一节")
        return
    rest = index_text[heading.end():]
    next_heading = re.search(r"^##\s+", rest, re.M)
    section = rest[: next_heading.start()] if next_heading else rest

    for child in sorted(p for p in docs_dir.iterdir() if p.is_dir()):
        if child.name.startswith("_"):
            continue
        if child.name not in section:
            err("C4", f"子目录 {child.name}/ 没有在「{DIRECTORY_SECTION}」一节里说明")


def check_summaries(docs_dir: Path) -> None:
    for path in iter_doc_paths(docs_dir):
        rel = path.relative_to(docs_dir).as_posix()
        if path.suffix.lower() in {".json", ".yaml", ".yml"}:
            try:
                data = json.loads(read_text(path))
            except (ValueError, TypeError):
                err("C5", f"文件不是合法 JSON：{rel}")
                continue
            if not (isinstance(data, dict) and isinstance(data.get("summary"), str)):
                err("C5", f"文件缺顶层 summary 字段：{rel}")
            continue
        head = read_text(path).splitlines()[:5]
        if not any(SUMMARY_RE.match(line.strip()) for line in head):
            err("C5", f"文档第一行缺 <!-- summary: ... -->：{rel}")


def check_links(docs_dir: Path) -> None:
    for path in all_markdown(docs_dir):
        rel = path.relative_to(docs_dir).as_posix()
        text = read_text(path)
        for match in LINK_RE.finditer(text):
            target = match.group(1).strip()
            if target.startswith(("http://", "https://", "mailto:", "//")):
                continue
            if target.startswith("#"):
                anchor = target[1:]
                if anchor and anchor not in anchors_of(text):
                    warn("C7", f"{rel} 里的锚点在本文件里找不到：{target}")
                continue
            file_part, _, anchor = target.partition("#")
            if not file_part:
                continue
            resolved = (path.parent / file_part).resolve()
            # 目录链接在 GitHub 上能渲染成文件列表，不算错。
            if not resolved.is_file() and not resolved.is_dir():
                err("C6", f"{rel} 里的链接指向不存在的文件：{target}")
                continue
            if anchor and anchor not in anchors_of(read_text(resolved)):
                warn("C7", f"{rel} 里的锚点在目标文件里找不到：{target}")


def check_generated(root: Path, docs_dir: Path) -> None:
    """校验生成物：source-hash 是否与源文件当前内容一致、是否带勿手改标记。"""
    for path in all_markdown(docs_dir):
        text = read_text(path)
        gen_match = GENERATED_BY_RE.search(text)
        if not gen_match:
            continue
        rel = path.relative_to(docs_dir).as_posix()

        if "勿手改" not in text:
            warn("C9", f"生成物没有「勿手改」提示：{rel}")

        sources_match = SOURCES_RE.search(text)
        hash_match = SOURCE_HASH_RE.search(text)
        if not sources_match or not hash_match:
            warn("C10", f"生成物缺少 sources / source-hash 标记：{rel}")
            continue

        sources = [s.strip() for s in sources_match.group(1).split(",") if s.strip()]
        missing = [s for s in sources if not (root / s).is_file()]
        if missing:
            err("C8", f"生成物 {rel} 的源文件不存在：{', '.join(missing)}")
            continue

        actual = "+".join(sha16(root / s) for s in sources)
        if actual != hash_match.group(1):
            err(
                "C8",
                f"生成物 {rel} 已过期或被人手改过："
                f"记录的 hash {hash_match.group(1)}，当前源算出 {actual}",
            )


def main() -> int:
    parser = argparse.ArgumentParser(description="校验 docs/ 文档体系是否自洽")
    parser.add_argument("project", nargs="?", default=".", help="项目根目录（默认当前目录）")
    args = parser.parse_args()

    root = Path(args.project).resolve()
    docs_dir = root / "docs"
    index_path = docs_dir / "README.md"

    if not docs_dir.is_dir():
        print(f"找不到目录：{docs_dir}", file=sys.stderr)
        return 2
    if not index_path.is_file():
        err("C1", f"缺少索引文件：{index_path.relative_to(root)}")
    else:
        index_text = read_text(index_path)
        check_index(root, docs_dir, index_text)
        check_directory_section(docs_dir, index_text)

    if docs_dir.is_dir():
        check_summaries(docs_dir)
        check_links(docs_dir)
        check_generated(root, docs_dir)

    for message in warnings:
        print(f"⚠ {message}")
    for message in errors:
        print(f"✗ {message}")

    print(
        f"\n{len(errors)} 个错误，{len(warnings)} 个警告。"
        + ("（有错误，必须修完再交付）" if errors else "（通过）")
    )
    return 1 if errors else 0


if __name__ == "__main__":
    # Windows 控制台默认 GBK，✓/✗/⚠ 这些符号编码不了会直接抛
    # UnicodeEncodeError 把脚本打断。统一按 UTF-8 输出。
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass
    raise SystemExit(main())
