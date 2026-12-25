#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""在「仓库」与「本机已安装的技能目录」之间同步。

用法:
    python scripts/sync_skill.py --install     # 仓库 → 本机技能目录（安装/更新）
    python scripts/sync_skill.py --pull        # 本机技能目录 → 仓库（回收本机改动）
    python scripts/sync_skill.py --status      # 只看差异，不改动
    python scripts/sync_skill.py --skill mmr   # 只处理某一个技能（默认全部）

仓库内的 skills/<技能名>/ 是单一真源；本机安装目录只是它的一份副本。

两种技能的装法不同:
    - 自包含技能（没有 package.json）：整个目录都装进去，references/ 与 scripts/ 要在本地可用。
    - CLI 支撑的技能（有 package.json）：只装 SKILL.md 与 manifest.json，CLI 本体由 npm 提供。
"""

import argparse
import filecmp
import io
import json
import os
import shutil
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILLS_DIR = os.path.join(ROOT, "skills")
# CLI 支撑的技能只同步这两个文件，CLI 本体走 npm
CLI_SKILL_FILES = ("SKILL.md", "manifest.json")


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


def is_cli_backed(skill_dir):
    """分发模型以 manifest.json 的 distribution 字段为准。

    早先是靠「目录里有没有 package.json」隐式判断的——那种约定工具读不到、
    也没人校验：给自包含技能顺手加一个 package.json，安装行为就变了。
    现在字段写在清单里，与 check_skills.py 的校验口径一致。
    """
    manifest_path = os.path.join(skill_dir, "manifest.json")
    if os.path.exists(manifest_path):
        try:
            with open(manifest_path, encoding="utf-8") as fh:
                dist = json.load(fh).get("distribution")
            if dist in ("self-contained", "cli-backed"):
                return dist == "cli-backed"
        except Exception:
            pass
    # 清单缺字段时退回旧判定，并提示补上
    print("  [提示] %s 的 manifest.json 没有 distribution 字段，按有无 package.json 判定"
          % os.path.basename(skill_dir))
    return os.path.exists(os.path.join(skill_dir, "package.json"))


def managed_files(skill_dir):
    """这个技能需要同步到本机的文件清单。"""
    if is_cli_backed(skill_dir):
        return [f for f in CLI_SKILL_FILES if os.path.exists(os.path.join(skill_dir, f))]
    out = []
    for base, dirs, files in os.walk(skill_dir):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("node_modules", "__pycache__")]
        for fn in sorted(files):
            if fn.startswith("."):
                continue
            rel = os.path.relpath(os.path.join(base, fn), skill_dir).replace("\\", "/")
            out.append(rel)
    return sorted(out)


def default_targets():
    """本机可能的技能目录。

    默认只装 Claude Code 目录，以及「该技能已经装过」的其它目录——不擅自往
    其它 agent 的目录里塞东西。要全装用 --all。
    """
    home = os.path.expanduser("~")
    return [
        os.path.join(home, ".claude", "skills"),
        os.path.join(home, ".agents", "skills"),
        os.path.join(home, ".codex", "skills"),
        os.path.join(home, ".opencode", "skills"),
    ]


def pick_targets(candidates, skills, all_agents):
    """已安装过的目录一律保留；未安装过的目录只有 --all 才纳入。"""
    picked = []
    for base in candidates:
        if not os.path.isdir(base):
            continue
        if all_agents or any(os.path.isdir(os.path.join(base, s)) for s in skills):
            picked.append(base)
    return picked


def should_install(base, name, all_agents):
    """这个技能该不该装进这个目录。

    早先的逻辑是「目录里只要有任何一个技能，就把全部技能装进去」——
    结果是：某个目录装过一个技能，另一个从没装过的技能也被塞了进去，
    与文档里「不擅自往其它 agent 的目录里塞东西」的承诺相反。
    现在按**技能**判断：这个技能已经装过 → 更新；没装过 → 只有 --all 才装。
    """
    if all_agents:
        return True
    return os.path.isdir(os.path.join(base, name))


def compare(skill_dir, target_dir, rels):
    """比较仓库与本机在受管文件上的差异。"""
    only_repo, only_target, changed = [], [], []
    for rel in rels:
        src = os.path.join(skill_dir, rel.replace("/", os.sep))
        dst = os.path.join(target_dir, rel.replace("/", os.sep))
        if not os.path.exists(dst):
            only_repo.append(rel)
        elif not filecmp.cmp(src, dst, shallow=False):
            changed.append(rel)
    return only_repo, only_target, changed


def install_skill(skill_dir, target_dir, rels):
    for rel in rels:
        src = os.path.join(skill_dir, rel.replace("/", os.sep))
        dst = os.path.join(target_dir, rel.replace("/", os.sep))
        parent = os.path.dirname(dst)
        if parent and not os.path.isdir(parent):
            os.makedirs(parent)
        shutil.copyfile(src, dst)


def pull_skill(skill_dir, target_dir, rels):
    for rel in rels:
        src = os.path.join(target_dir, rel.replace("/", os.sep))
        dst = os.path.join(skill_dir, rel.replace("/", os.sep))
        if not os.path.exists(src):
            continue
        parent = os.path.dirname(dst)
        if parent and not os.path.isdir(parent):
            os.makedirs(parent)
        shutil.copyfile(src, dst)


STATE_FILE = os.path.join(ROOT, "install-state.json")


def load_state():
    if not os.path.exists(STATE_FILE):
        return {}
    try:
        with open(STATE_FILE, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return {}


def save_state(state):
    with open(STATE_FILE, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(state, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def record_install(base, name, version):
    """记录「这个技能装到了哪些 agent 目录、什么版本、什么时候装的」。"""
    state = load_state()
    key = os.path.normpath(base).replace("\\", "/")
    entry = state.setdefault(key, {})
    entry[name] = {"version": version, "installedAt": time.strftime("%Y-%m-%dT%H:%M:%S")}
    save_state(state)


def skill_version(skill_dir):
    path = os.path.join(skill_dir, "manifest.json")
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh).get("version", "")
    except Exception:
        return ""


def main():
    ap = argparse.ArgumentParser(description="仓库与本机技能目录同步")
    ap.add_argument("--skill", default=None, help="只处理某一个技能，默认全部")
    ap.add_argument("--install", action="store_true", help="仓库 → 本机")
    ap.add_argument("--pull", action="store_true", help="本机 → 仓库")
    ap.add_argument("--status", action="store_true", help="只看差异")
    ap.add_argument("--target", default=None, help="指定目标技能目录")
    ap.add_argument("--all", action="store_true", help="装到所有已知的 agent 技能目录")
    args = ap.parse_args()

    skills = skill_dirs()
    if args.skill:
        skills = [s for s in skills if s[0] == args.skill]
        if not skills:
            print("仓库内找不到技能: %s" % args.skill)
            return 2
    if not skills:
        print("skills/ 下没有带 manifest.json 的技能目录")
        return 2

    names = [n for n, _ in skills]
    targets = [args.target] if args.target else pick_targets(
        default_targets(), names, args.all)
    if not targets:
        print("本机没有找到技能目录，候选位置：")
        for t in default_targets():
            print("  %s" % t)
        return 2

    for base in targets:
        label = base
        for name, skill_dir in skills:
            target = os.path.join(base, name)
            rels = managed_files(skill_dir)
            mode = "CLI 支撑，只同步 %s" % ", ".join(rels) if is_cli_backed(skill_dir) else "整目录"
            if not args.status and not args.pull and not should_install(base, name, args.all):
                print("[%s] %s 未安装（该目录里没有它，不擅自塞进去；要装用 --all 或 --skill）" % (label, name))
                continue
            if args.status:
                if not os.path.isdir(target):
                    print("[%s] %s 未安装" % (label, name))
                    continue
                only_repo, _only_target, changed = compare(skill_dir, target, rels)
                if not (only_repo or changed):
                    print("[%s] %s 与仓库一致" % (label, name))
                    continue
                print("[%s] %s 差异：" % (label, name))
                for rel in only_repo:
                    print("  仅仓库有 : %s" % rel)
                for rel in changed:
                    print("  内容不同 : %s" % rel)
            elif args.install:
                if os.path.isdir(target):
                    only_repo, _only_target, changed = compare(skill_dir, target, rels)
                    if not (only_repo or changed):
                        print("[%s] %s 已是最新，跳过" % (label, name))
                        continue
                os.makedirs(target, exist_ok=True)
                install_skill(skill_dir, target, rels)
                record_install(base, name, skill_version(skill_dir))
                print("[%s] %s 已安装 %d 个文件（%s）" % (label, name, len(rels), mode))
            elif args.pull:
                if not os.path.isdir(target):
                    print("[%s] %s 未安装，跳过" % (label, name))
                    continue
                pull_skill(skill_dir, target, rels)
                print("[%s] %s 已回收 %d 个文件到仓库" % (label, name, len(rels)))
            else:
                print("请指定 --install / --pull / --status")
                return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
