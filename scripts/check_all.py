#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一条命令跑完全部校验。

    python scripts/check_all.py

分两层（见 shared/quality/script-contract.md）：

    仓库级   scripts/check_skills.py
              元信息一致性 + 通用 Markdown 结构 + 链接可达 + SKILL.md 体量

    领域级   各技能自带的 scripts/check_*.py
              只查自己产物的专属规范

领域校验器检查的是「这个技能产出的东西」，不是技能自己的说明文档，
所以喂给它的是**样例产物**（通常是 assets/ 下的模板）——模板本身就是最典型的产物，
用它当夹具，既能守住结构，又不会漏检。没有夹具的技能显式跳过并说明原因，
而不是拿不相干的文件去凑数——那正是本仓库曾经踩过的坑。

退出码：0 = 全部通过；非 0 = 有 ERROR。
"""

import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILLS_DIR = os.path.join(ROOT, "skills")

# 技能名 -> (领域校验脚本, 作为样例被检查的产物)
DOMAIN_CHECKS = {
    "md-note-writer": ("scripts/check_note.py",
                       ["assets/templates/tutorial.md", "assets/templates/concept.md"]),
    "project-iteration": ("scripts/check_brief.py", ["assets/brief-template.md"]),
    "project-docs": ("scripts/check_docs.py", ["tests/fixture"]),
    # 评审报告校验器：先跑夹具（0 错 0 警的样例），再跑脚本自带的正例与反例
    "annotation-review": ("scripts/check_remarks.py", ["tests/fixture/review-clean.md", "--selftest"]),
}

# 有意跳过的领域校验：说明为什么（没有夹具就不要拿不相干的文件去凑数）
DOMAIN_SKIPPED = {}


def run(label, argv):
    print("\n--- %s ---" % label)
    print("$ " + " ".join(os.path.basename(a) for a in argv))
    proc = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    out = (proc.stdout or "") + (proc.stderr or "")
    try:
        sys.stdout.write(out)
    except UnicodeEncodeError:
        sys.stdout.write(out.encode("utf-8", "replace").decode("utf-8", "replace"))
    return proc.returncode


def main():
    # 控制台默认 GBK，脚本输出里有中文与符号时要能写出去
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    failed = []

    rc = run("仓库结构与元信息", [sys.executable, os.path.join("scripts", "check_skills.py")])
    if rc != 0:
        failed.append("check_skills.py")

    if os.path.isdir(SKILLS_DIR):
        for name in sorted(os.listdir(SKILLS_DIR)):
            d = os.path.join(SKILLS_DIR, name)
            if not os.path.isdir(d):
                continue
            if name in DOMAIN_SKIPPED:
                print("\n--- %s · 领域校验跳过 ---" % name)
                print("    " + DOMAIN_SKIPPED[name])
                continue
            entry = DOMAIN_CHECKS.get(name)
            if not entry:
                continue
            script, targets = entry
            spath = os.path.join(d, script.replace("/", os.sep))
            if not os.path.exists(spath):
                continue
            argv = [sys.executable, spath]
            for t in targets:
                if t.startswith("--"):          # 传给校验器的开关（如 --selftest）
                    argv.append(t)
                    continue
                tpath = os.path.join(d, t.replace("/", os.sep))
                if not os.path.exists(tpath):
                    continue
                # 校验器收目录就传目录、收文件就传文件，这里按实际存在的东西传
                argv.append(tpath)
            rc = run("%s · %s" % (name, script), argv)
            if rc != 0:
                failed.append("%s/%s" % (name, script))

    print("\n" + "=" * 60)
    if failed:
        print("未通过：%s" % ", ".join(failed))
        print("另有 mmr 的测试套件：npm test")
        return 1
    print("全部通过。另有 mmr 的测试套件：npm test")
    return 0


if __name__ == "__main__":
    sys.exit(main())
