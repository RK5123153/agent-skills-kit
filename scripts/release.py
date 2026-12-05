#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""打发布件：把仓库里每个技能目录打成不可变 zip，生成 SHA-256 校验和，并改写 README 里的下载链接。

用法:
    python scripts/release.py                # 打所有技能
    python scripts/release.py --skill mmr    # 只打某一个
    python scripts/release.py --check        # 只校验，不产出

产物:
    dist/<技能名>-<版本>.zip
    dist/<技能名>-<版本>.zip.sha256

设计要点:
    - 版本号唯一来源是 skills/<技能名>/manifest.json 的 version 字段。带 package.json 的技能
      （即由 CLI 支撑的技能）还会核对 npm 包版本，两者不一致直接报错，避免发出去两个版本号。
    - zip 内文件按固定顺序写入，时间戳固定，不写本机绝对路径，同样的内容打出同样的字节。
    - 校验和用 sha256sum 兼容格式（`<哈希>  <文件名>`），可直接 `sha256sum -c` 校验。
    - 下载链接用固定标记改写：根 README 用 `<!-- download:<技能名> -->`，技能自己的 README 用
      `<!-- download-link -->`。重复执行不产生差异。
"""

import argparse
import hashlib
import io
import json
import os
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILLS_DIR = os.path.join(ROOT, "skills")
DIST_DIR = os.path.join(ROOT, "dist")


def skill_dirs():
    """仓库里所有技能目录，按名字排序。"""
    out = []
    if not os.path.isdir(SKILLS_DIR):
        return out
    for name in sorted(os.listdir(SKILLS_DIR)):
        d = os.path.join(SKILLS_DIR, name)
        if os.path.isdir(d) and os.path.exists(os.path.join(d, "manifest.json")):
            out.append((name, d))
    return out


def read_json(path):
    with io.open(path, encoding="utf-8") as f:
        return json.load(f)


def skill_version(name, skill_dir):
    """取技能版本，并核对带 npm 包时版本是否一致。"""
    manifest = read_json(os.path.join(skill_dir, "manifest.json"))
    version = manifest["version"]
    pkg_path = os.path.join(skill_dir, "package.json")
    if os.path.exists(pkg_path):
        pkg = read_json(pkg_path)
        if pkg.get("version") != version:
            raise SystemExit(
                "版本不一致：skills/%s/manifest.json 是 %s，package.json 是 %s"
                % (name, version, pkg.get("version")))
        if pkg.get("name") != name:
            raise SystemExit(
                "包名不一致：目录名 %s，package.json 的 name 是 %s" % (name, pkg.get("name")))
    return version


def collect_files(skill_dir):
    """收集技能目录内的文件（相对路径），按路径排序以保证可复现。"""
    out = []
    for base, dirs, files in os.walk(skill_dir):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d != "node_modules")
        for fn in sorted(files):
            if fn.startswith("."):
                continue
            full = os.path.join(base, fn)
            rel = os.path.relpath(full, skill_dir).replace("\\", "/")
            out.append((rel, full))
    return sorted(out)


def build_zip(skill_name, skill_dir, out_path):
    files = collect_files(skill_dir)
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for rel, full in files:
            # 归档内统一放在 <技能名>/ 前缀下，解压后直接得到技能目录
            info = zipfile.ZipInfo("%s/%s" % (skill_name, rel), date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            with io.open(full, "rb") as f:
                zf.writestr(info, f.read())
    return files


def sha256_of(path):
    h = hashlib.sha256()
    with io.open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def write_checksum(zip_path):
    digest = sha256_of(zip_path)
    name = os.path.basename(zip_path)
    with io.open(zip_path + ".sha256", "w", encoding="utf-8", newline="\n") as f:
        f.write("%s  %s\n" % (digest, name))
    return digest


def owner_name():
    """仓库 owner 取自 marketplace.json，避免发布件里留下占位符。"""
    path = os.path.join(ROOT, ".claude-plugin", "marketplace.json")
    if os.path.exists(path):
        with io.open(path, encoding="utf-8") as f:
            return read_json(path).get("owner", {}).get("name", "<owner>")
    return "<owner>"


def release_url(skill_name, version):
    tag = "%s-v%s" % (skill_name, version)
    return ("https://github.com/%s/agent-skills-kit/releases/download/%s/%s-%s.zip"
            % (owner_name(), tag, skill_name, version))


def update_links(skill_name, version):
    """把根 README 与技能 README 里的下载链接标记替换成带 tag 的不可变链接。"""
    url = release_url(skill_name, version)
    changed = []

    marker = "<!-- download:%s -->" % skill_name
    for fn in ("README.md", "README.zh-CN.md"):
        root_readme = os.path.join(ROOT, fn)
        if not os.path.exists(root_readme):
            continue
        with io.open(root_readme, encoding="utf-8") as f:
            text = f.read()
        if marker in text:
            with io.open(root_readme, "w", encoding="utf-8", newline="\n") as f:
                f.write(text.replace(marker, url))
            changed.append(fn)

    for fn in ("README.md", "README.zh-CN.md"):
        path = os.path.join(SKILLS_DIR, skill_name, fn)
        if not os.path.exists(path):
            continue
        with io.open(path, encoding="utf-8") as f:
            text = f.read()
        if "<!-- download-link -->" in text:
            with io.open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(text.replace("<!-- download-link -->", url))
            changed.append("skills/%s/%s" % (skill_name, fn))
    return changed


def main():
    ap = argparse.ArgumentParser(description="打技能发布件")
    ap.add_argument("--skill", default=None, help="只打某一个技能，默认全部")
    ap.add_argument("--check", action="store_true", help="只校验不产出")
    args = ap.parse_args()

    skills = skill_dirs()
    if args.skill:
        skills = [s for s in skills if s[0] == args.skill]
        if not skills:
            print("找不到技能: %s" % args.skill)
            return 2
    if not skills:
        print("skills/ 下没有带 manifest.json 的技能目录")
        return 2

    if not os.path.isdir(DIST_DIR):
        os.makedirs(DIST_DIR)

    for name, skill_dir in skills:
        version = skill_version(name, skill_dir)
        files = collect_files(skill_dir)
        if args.check:
            print("[%s] v%s，%d 个文件" % (name, version, len(files)))
            for rel, _ in files:
                print("    %s" % rel)
            continue
        zip_name = "%s-%s.zip" % (name, version)
        zip_path = os.path.join(DIST_DIR, zip_name)
        if os.path.exists(zip_path):
            os.remove(zip_path)
        build_zip(name, skill_dir, zip_path)
        digest = write_checksum(zip_path)
        changed = update_links(name, version)
        print("[%s] v%s → dist/%s（%d 字节，%d 个文件）" % (
            name, version, zip_name, os.path.getsize(zip_path), len(files)))
        print("     sha256 %s" % digest)
        if changed:
            print("     已改写下载链接: %s" % ", ".join(changed))
    return 0


if __name__ == "__main__":
    sys.exit(main())
