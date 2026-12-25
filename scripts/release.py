#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""打发布件：把仓库里每个技能目录打成不可变 zip，生成 SHA-256 校验和，并改写 README 里的下载链接。

用法:
    python scripts/release.py                # 打所有技能
    python scripts/release.py --skill mmr    # 只打某一个
    python scripts/release.py --check        # 只校验，不产出
    python scripts/release.py --force        # 允许覆盖同版本号的既有产物（默认拒绝）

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
    - 标记是一次性的：发布一次就被真实链接替换掉了。所以脚本还会用正则把已经写死的旧版
      下载链接（连同旁边的版本号）换成新的，标记没了也能自动刷新，重复执行不产生差异。
    - 同版本号的产物不会被静默覆盖——那是已发布的不可变产物。要重新打同一个版本号，
      必须显式加 --force；正常做法是先把版本号 bump 上去再打包。
"""

import argparse
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILLS_DIR = os.path.join(ROOT, "skills")
DIST_DIR = os.path.join(ROOT, "dist")


def preflight():
    """打包前先跑仓库级校验：不合规的技能不允许发布。

    校验的是「元信息一致 + 必备文件 + SKILL.md 体量 + Markdown 结构」，
    与 npm run check 的第一层相同。
    """
    checker = os.path.join(ROOT, "scripts", "check_skills.py")
    if not os.path.exists(checker):
        return
    print("=== 打包前校验 ===")
    proc = subprocess.run([sys.executable, checker, "--skip-release-state"], cwd=ROOT)
    if proc.returncode != 0:
        print("仓库级校验未通过，已中止打包。先跑 npm run check 修好。")
        sys.exit(proc.returncode)


def skill_dirs():
    """仓库里所有技能目录，按名字排序。

    `skills/` 下每个子目录都必须是一个**完整的**技能：manifest.json 与
    SKILL.md 缺一不可。少了就报错退出，而不是悄悄把它从打包清单里划掉 ——
    静默跳过会让「技能文件丢了」这件事潜伏到发布之后才被发现。
    """
    out = []
    if not os.path.isdir(SKILLS_DIR):
        return out
    for name in sorted(os.listdir(SKILLS_DIR)):
        d = os.path.join(SKILLS_DIR, name)
        if not os.path.isdir(d) or name.startswith(".") or name == "node_modules":
            continue
        missing = [
            fn
            for fn in ("manifest.json", "SKILL.md")
            if not os.path.exists(os.path.join(d, fn))
        ]
        if missing:
            raise SystemExit(
                "技能 %s 缺少必需文件：%s\n"
                "  （skills/ 下的每个子目录都必须是一个完整技能，"
                "少文件会让它被静默排除在打包清单之外）" % (name, "、".join(missing))
            )
        out.append((name, d))
    return out


def read_json(path):
    with io.open(path, encoding="utf-8") as f:
        return json.load(f)


def read_text(path):
    """按原样读文本，不做行尾转换。"""
    with io.open(path, "r", encoding="utf-8", newline="") as f:
        return f.read()


def write_text(path, text):
    """按原样写文本，不做行尾转换——免得整篇文件的行尾被翻来覆去地改。"""
    with io.open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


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
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in ("node_modules", "__pycache__"))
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


def _versioned_link_pattern(skill_name):
    """匹配「Download v0.2.0 .zip <旧 URL>」这种带版本号的整段。

    标签里的版本号和 URL 里的版本号必须一致（用反向引用约束），免得只改一半。
    """
    return (r"v(?P<ver>[0-9][0-9A-Za-z.\-]*)\s+\.zip\s+"
            r"https://github\.com/[^\s)\"'>]+/releases/download/"
            + re.escape(skill_name) + r"-v(?P=ver)/"
            + re.escape(skill_name) + r"-(?P=ver)\.zip")


def _bare_link_pattern(skill_name):
    """匹配某个技能已经写死的下载链接（版本号不限）。

    末尾的负向前瞻保证 `....zip.sha256` 不会被误当成 `....zip` 命中。
    """
    return (r"https://github\.com/[^\s)\"'>]+/releases/download/"
            + re.escape(skill_name) + r"-v[0-9A-Za-z.\-]+/"
            + re.escape(skill_name) + r"-[0-9A-Za-z.\-]+\.zip(?![0-9A-Za-z.\-])")


def refresh_versioned_links(text, skill_name, version, url):
    """把已经写死的旧版下载链接（连同旁边的版本号标签）换成新的。

    先替换「标签 + URL」的整段，这样「Download v0.2.0 .zip」里的版本号也会一起更新；
    再兜底替换裸 URL。两次替换都是幂等的。
    """
    text = re.sub(_versioned_link_pattern(skill_name),
                  lambda m: "v%s .zip %s" % (version, url), text)
    text = re.sub(_bare_link_pattern(skill_name), lambda m: url, text)
    return text


def update_links(skill_name, version):
    """把根 README 与技能 README 里的下载链接更新成带 tag 的不可变链接。

    认两种来源：
      1. 固定标记（首次发布用）：根 README 的 `<!-- download:<技能名> -->`、
         技能自己 README 的 `<!-- download-link -->`。
      2. 已经写死的旧版链接：标记是一次性的，发布一次就被真实链接替换掉了；
         这时用正则把旧版本号和旧 URL 一起换成新的。
    重复执行不产生差异。
    """
    url = release_url(skill_name, version)
    changed = []

    marker = "<!-- download:%s -->" % skill_name
    for fn in ("README.md", "README.zh-CN.md"):
        root_readme = os.path.join(ROOT, fn)
        if not os.path.exists(root_readme):
            continue
        text = read_text(root_readme)
        # 替换后的形态与「已发布」那一行保持一致：Download v1.0.0 .zip <URL>
        new = text.replace(marker, "v%s .zip %s" % (version, url))
        new = refresh_versioned_links(new, skill_name, version, url)
        if new != text:
            write_text(root_readme, new)
            changed.append(fn)

    for fn in ("README.md", "README.zh-CN.md"):
        path = os.path.join(SKILLS_DIR, skill_name, fn)
        if not os.path.exists(path):
            continue
        text = read_text(path)
        new = text.replace("<!-- download-link -->", url)
        if new != text:
            write_text(path, new)
            changed.append("skills/%s/%s" % (skill_name, fn))
    return changed


STATE_FILE = os.path.join(ROOT, "release-state.json")


def update_release_state(name, version):
    """打包成功后记录「这个技能已发布到哪一版」。

    这份状态是入库的：它让「仓库领先于发布」变成显式的一行，
    而不是只藏在根 README 的下载链接里（读者点下去拿到的是旧版）。
    """
    state = {}
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, encoding="utf-8") as fh:
                state = json.load(fh)
        except Exception:
            state = {}
    state[name] = {
        "published": version,
        "tag": "%s-v%s" % (name, version),
        "url": release_url(name, version),
    }
    with open(STATE_FILE, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(state, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    print("  已更新 release-state.json：%s 发布版本 -> %s" % (name, version))


def main():
    preflight()
    ap = argparse.ArgumentParser(description="打技能发布件")
    ap.add_argument("--skill", default=None, help="只打某一个技能，默认全部")
    ap.add_argument("--check", action="store_true", help="只校验不产出")
    ap.add_argument("--force", action="store_true",
                    help="允许覆盖同版本号的既有产物（默认拒绝）")
    ap.add_argument("--relink", action="store_true",
                    help="只刷新下载链接与 release-state.json，不重新打包")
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

    refused = []
    for name, skill_dir in skills:
        version = skill_version(name, skill_dir)
        files = collect_files(skill_dir)
        if args.relink:
            changed = update_links(name, version)
            update_release_state(name, version)
            print("[%s] v%s → 只刷新链接与发布状态（改动了 %s）" % (
                name, version, ", ".join(changed) if changed else "无"))
            continue
        if args.check:
            print("[%s] v%s，%d 个文件" % (name, version, len(files)))
            for rel, _ in files:
                print("    %s" % rel)
            continue
        zip_name = "%s-%s.zip" % (name, version)
        zip_path = os.path.join(DIST_DIR, zip_name)
        if os.path.exists(zip_path) and not args.force:
            print("[拒绝] 目标产物已存在: dist/%s" % zip_name)
            print("  技能 %s 的 v%s 已经打过包了。同一个版本号再打一次会改变字节，" % (name, version))
            print("  等于篡改已发布的不可变产物——下载链接早就钉在 %s-v%s 这个 tag 上了。" % (
                name, version))
            print("  正确做法：先把 skills/%s/manifest.json（带 package.json 的还要一起改）" % name)
            print("            的版本号 bump 上去，再重新打包。")
            print("  确实要原地重建同一个版本：加 --force。")
            refused.append((name, version))
            continue
        if os.path.exists(zip_path):
            print("[警告] --force：覆盖已存在的产物 dist/%s" % zip_name)
            os.remove(zip_path)
        build_zip(name, skill_dir, zip_path)
        digest = write_checksum(zip_path)
        changed = update_links(name, version)
        update_release_state(name, version)
        print("[%s] v%s → dist/%s（%d 字节，%d 个文件）" % (
            name, version, zip_name, os.path.getsize(zip_path), len(files)))
        print("     sha256 %s" % digest)
        if changed:
            print("     已改写下载链接: %s" % ", ".join(changed))

    if refused:
        print("")
        print("有 %d 个技能没有打包（目标产物已存在）：%s" % (
            len(refused), ", ".join("%s v%s" % r for r in refused)))
        print("要覆盖就加 --force；要发新版就先 bump 版本号。")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
