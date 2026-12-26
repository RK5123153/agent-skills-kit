#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""答题卡生成器：把一份 JSON 答题数据渲染成带复制按钮的 HTML 答题卡。

用法
----
    python scripts/make_card.py <card.json> <out.html>

    python scripts/make_card.py assets/card-example.json "$ORCA_CHAT_SCRATCH_DIR/annotationrobot-answer-card-<对战ID>-<序号>.html"

输出路径随命令行给，脚本里不写死任何路径。
**生成到会话临时目录**：$ORCA_CHAT_SCRATCH_DIR 是"不往 C 盘写"规矩的唯一例外，主人已同意。

交付方式：页面生成到会话临时目录，在回复里内嵌显示，不另开文件给主人看。
回复里单独一行写：

    ::orca-visual{file="<纯文件名>" title="答题卡"}

file 只写纯文件名，不写路径。文件名以 `annotationrobot-` 开头，每次新起一个名字，
不覆盖旧文件；任务结束后，会话临时目录里 `annotationrobot-*.html` 由每日定时清理删除
（超过 24 小时），正在进行的会话不删。

生成前先过 `python scripts/check_remarks.py --card <card.json>`（0 错）。

内嵌显示的要求（当前输出已符合，别改坏）：页面不设 100vh；不给 body 加侧边距或居中；
用 Orca 主题变量并带 fallback；单页 512 KB 以内。

答题数据怎么填（字段说明）
--------------------------
    question / battleId / left / right / note
                            页面抬头；note 是给填卡人的提醒（例如左右是怎么核对的）
    dims[]                  七个维度，顺序和名字必须跟平台答题卡一致
      name                  维度名（平台原文）
      choice                左边好 / 右边好 / 都好 / 都坏 / 跳过
      remark                只有「综合满意度」用：一个总备注框，没有标签
      options               该维度平台上的全部标签（平台原文，照抄）
      left / right          其余六维用：
        remark              填进「左模型备注 / 右模型备注」的正文；
                            只能写备注，不能出现标签名或"标签："字样
        tags                该侧要勾的标签，必须是 options 里有的

生成时会校验：单选取值合法、标签在平台清单内、备注里没有"标签"字样、备注不空。
更完整的检查用 `python scripts/check_remarks.py --card <card.json>`
（判断规则与评审报告共用同一套：标签跟着结论走、平局两边都要有依据、备注文风）。

页面本身不依赖脚本就能看全内容；脚本只负责复制按钮。
复制按钮的实现是量过的：不抢焦点、不建离屏元素，点完页面不滚动——
别改成 focus()，也别塞离屏 textarea。
"""

import html
import json
import os
import sys

CHOICES = ["左边好", "右边好", "都好", "都坏", "跳过"]
DIMS = ["综合满意度", "指令理解与遵循", "材料忠实与事实错误",
        "计算与逻辑", "专业与价值", "信息呈现", "视觉美感"]


def esc(s):
    return html.escape(str(s), quote=True)


def validate(data):
    """生成前的自检：不合规就直接报错，不产出半成品页面。"""
    problems = []
    dims = data.get("dims") or []
    if len(dims) != 7:
        problems.append("维度数是 %d，平台答题卡是 7 个" % len(dims))
    for i, d in enumerate(dims):
        name = d.get("name", "?")
        choice = d.get("choice")
        if choice not in CHOICES:
            problems.append("%s：单选 %r 不合法，只能是 %s" % (name, choice, " / ".join(CHOICES)))
        if "remark" in d:
            # 综合满意度：一个总备注框，没有标签
            if not str(d.get("remark", "")).strip():
                problems.append("%s：总备注是空的" % name)
            if d.get("left") or d.get("right"):
                problems.append("%s：综合满意度只有一个总备注框，不要写 left/right" % name)
            continue
        opts = list(d.get("options") or [])
        if not opts:
            problems.append("%s：缺 options（平台这一维的标签清单）" % name)
        for side in ("left", "right"):
            if side not in d:
                problems.append("%s：缺 %s" % (name, side))
                continue
            remark = str(d[side].get("remark", "")).strip()
            if not remark:
                problems.append("%s %s：备注是空的" % (name, side))
            if "标签" in remark:
                problems.append("%s %s：备注里混进了标签字样，标签只写在标签栏" % (name, side))
            for t in d[side].get("tags", []):
                if t not in opts:
                    problems.append("%s %s：标签 %r 不在平台清单里" % (name, side, t))
    if problems:
        for p in problems:
            print("ERROR:", p, file=sys.stderr)
        raise SystemExit(1)


def render(data):
    out = []
    a = out.append
    a("<!doctype html>\n<html lang=\"zh-CN\">\n<head>\n<meta charset=\"utf-8\">\n")
    a("<title>答题卡 · %s</title>\n" % esc(data.get("question", "")))
    a("""<style>
:root{color-scheme:light dark}
body{margin:0;background:var(--background,#fff);color:var(--foreground,#171717);
  font-family:var(--font-sans,system-ui,"Microsoft YaHei","PingFang SC",sans-serif);font-size:14px;line-height:1.65}
.head{padding:4px 2px 12px}
.head h1{margin:0 0 4px;font-size:18px;font-weight:650}
.head .meta{color:var(--muted-foreground,#6b7280);font-size:12.5px}
.head .note{margin-top:8px;padding:8px 12px;border:1px solid var(--border,#e5e7eb);border-left:3px solid var(--accent,#2563eb);
  border-radius:var(--radius,8px);background:var(--muted,#f6f7f9);font-size:12.5px}
.how{margin:10px 0 0;color:var(--muted-foreground,#6b7280);font-size:12.5px}
.sum{width:100%;border-collapse:collapse;margin:12px 0 4px;font-size:13px}
.sum th,.sum td{border:1px solid var(--border,#e5e7eb);padding:6px 8px;text-align:left;vertical-align:top}
.sum th{background:var(--muted,#f6f7f9);font-weight:600;white-space:nowrap}
.sum td.c{white-space:nowrap;font-weight:600}
.dim{margin-top:14px;padding:16px;border:1px solid var(--border,#e5e7eb);border-radius:var(--radius,10px);background:var(--card,#fff)}
.dim h2{margin:0 0 10px;font-size:15px;font-weight:650}
.dim h2 small{font-weight:400;color:var(--muted-foreground,#6b7280);font-size:12px;margin-left:6px}
.radios{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:12px}
.radio{display:inline-flex;align-items:center;gap:6px;padding:3px 10px;border:1px solid var(--border,#e5e7eb);border-radius:999px;
  color:var(--muted-foreground,#6b7280);font-size:13px}
.radio.on{border-color:var(--accent,#2563eb);background:var(--accent,#2563eb);color:var(--accent-foreground,#fff);font-weight:600}
.radio i{font-style:normal;font-size:12px}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:12px}
@media (max-width:720px){.grid{grid-template-columns:1fr}}
.side{border:1px solid var(--border,#e5e7eb);border-radius:var(--radius,8px);padding:12px;background:var(--background,#fff)}
.side h3{margin:0 0 8px;font-size:13px;font-weight:600;display:flex;align-items:center;justify-content:space-between;gap:8px}
.box{position:relative}
.box .txt{white-space:pre-wrap;word-break:break-word;padding:10px 12px;border:1px solid var(--input,#d1d5db);border-radius:var(--radius,8px);
  background:var(--background,#fff);font-size:13.5px;line-height:1.7}
.box .txt.sel{outline:2px solid var(--ring,#2563eb);outline-offset:1px}
.copy{display:none;align-items:center;gap:4px;padding:2px 10px;border:1px solid var(--border,#e5e7eb);border-radius:999px;background:var(--secondary,#f3f4f6);
  color:var(--secondary-foreground,#111);font-size:12px;font-weight:500;cursor:pointer;font-family:inherit;line-height:1.6}
.copy:hover{background:var(--accent,#2563eb);color:var(--accent-foreground,#fff);border-color:var(--accent,#2563eb)}
.copy.ok{background:#16a34a;border-color:#16a34a;color:#fff}
.copy.warn{background:#d97706;border-color:#d97706;color:#fff}
.js .copy{display:inline-flex}
.tags{margin-top:10px}
.tags .lab{font-size:12px;color:var(--muted-foreground,#6b7280);margin-bottom:6px}
.tags .list{display:flex;flex-wrap:wrap;gap:6px}
.tag{display:inline-flex;align-items:center;gap:5px;padding:2px 9px;border:1px solid var(--border,#e5e7eb);border-radius:6px;font-size:12.5px;
  color:var(--muted-foreground,#6b7280);background:var(--background,#fff)}
.tag.on{border-color:var(--accent,#2563eb);background:var(--accent,#2563eb);color:var(--accent-foreground,#fff);font-weight:600}
.tags .none{font-size:12.5px;color:var(--muted-foreground,#6b7280)}
.foot{padding:10px 2px 4px;color:var(--muted-foreground,#6b7280);font-size:12px}
</style>
</head>
<body>
""")
    a("<div class=\"head\">\n<h1>答题卡 · %s</h1>\n" % esc(data.get("question", "")))
    a("<div class=\"meta\">对战 ID：%s ｜ 左边 = %s ｜ 右边 = %s</div>\n" % (
        esc(data.get("battleId", "")), esc(data.get("left", "")), esc(data.get("right", ""))))
    if data.get("note"):
        a("<div class=\"note\">%s</div>\n" % esc(data["note"]))
    a("</div>\n")
    a("<div class=\"how\">怎么用：单选点下面高亮的那一项；每个备注框点右上角“复制”，粘贴到答题卡同名框里；标签只勾高亮的，其余不勾。备注框里只有备注，标签在标签栏勾。</div>\n")

    # 顶部一览
    a("<table class=\"sum\">\n<tr><th>维度</th><th>单选</th><th>左模型标签</th><th>右模型标签</th></tr>\n")
    for d in data["dims"]:
        if "remark" in d:
            lt = rt = "—"
        else:
            lt = "、".join(d["left"].get("tags", [])) or "不勾"
            rt = "、".join(d["right"].get("tags", [])) or "不勾"
        a("<tr><td>%s</td><td class=\"c\">%s</td><td>%s</td><td>%s</td></tr>\n" % (
            esc(d.get("name", "")), esc(d.get("choice", "")), esc(lt), esc(rt)))
    a("</table>\n")

    for i, d in enumerate(data["dims"]):
        a("<section class=\"dim\">\n")
        a("<h2>%s<small>第 %d 维</small></h2>\n" % (esc(d.get("name", "")), i + 1))
        a("<div class=\"radios\">")
        for c in CHOICES:
            on = " on" if c == d.get("choice") else ""
            mark = "●" if c == d.get("choice") else "○"
            a("<span class=\"radio%s\"><i>%s</i>%s</span>" % (on, mark, esc(c)))
        a("</div>\n")
        if "remark" in d:
            a("<div class=\"side\">\n<h3>综合满意度备注<button class=\"copy\" data-target=\"r%d\" type=\"button\">复制</button></h3>\n" % i)
            a("<div class=\"box\"><div class=\"txt\" id=\"r%d\">%s</div></div>\n</div>\n" % (i, esc(d["remark"])))
        else:
            a("<div class=\"grid\">\n")
            for key, title in (("left", "左模型"), ("right", "右模型")):
                side = d[key]
                a("<div class=\"side\">\n")
                a("<h3>%s备注<button class=\"copy\" data-target=\"r%d-%s\" type=\"button\">复制</button></h3>\n" % (title, i, key))
                a("<div class=\"box\"><div class=\"txt\" id=\"r%d-%s\">%s</div></div>\n" % (i, key, esc(side.get("remark", ""))))
                tags = side.get("tags", [])
                a("<div class=\"tags\">\n<div class=\"lab\">%s标签选择</div>\n<div class=\"list\">\n" % title)
                for opt in d.get("options", []):
                    on = " on" if opt in tags else ""
                    mark = "☑" if opt in tags else "☐"
                    a("<span class=\"tag%s\"><i>%s</i>%s</span>" % (on, mark, esc(opt)))
                if not tags:
                    a("<span class=\"none\">这侧不勾</span>")
                a("\n</div>\n</div>\n</div>\n")
            a("</div>\n")
        a("</section>\n")

    a("<div class=\"foot\">备注文字与《标注评审报告》一致；改答案只改 JSON 数据再重新生成。</div>\n")
    a("""<script>
(function(){
  document.documentElement.className += " js";
  function flash(btn, cls, text){
    var old = btn.textContent;
    btn.className = "copy " + cls;
    btn.textContent = text;
    setTimeout(function(){ btn.className = "copy"; btn.textContent = old; }, 1600);
  }
  function restoreSel(saved){
    var s = window.getSelection();
    s.removeAllRanges();
    for (var i = 0; i < saved.length; i++) s.addRange(saved[i]);
  }
  function selectBox(el){
    var s = window.getSelection();
    var saved = [];
    for (var i = 0; i < s.rangeCount; i++) saved.push(s.getRangeAt(i).cloneRange());
    var r = document.createRange();
    r.selectNodeContents(el);
    s.removeAllRanges();
    s.addRange(r);
    return saved;
  }
  // 兜底复制：只选中框内文字再复制，不抢焦点、不建离屏元素，页面不会滚动
  function legacy(btn, el){
    var saved = selectBox(el);
    var ok = false;
    try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
    if (ok) { restoreSel(saved); flash(btn, "ok", "已复制 ✓"); return; }
    el.className = "txt sel";
    flash(btn, "warn", "已选中，按 Ctrl+C");
    setTimeout(function(){ el.className = "txt"; }, 2500);
  }
  document.addEventListener("click", function(ev){
    var btn = ev.target.closest ? ev.target.closest(".copy") : null;
    if (!btn) return;
    var el = document.getElementById(btn.getAttribute("data-target"));
    if (!el) return;
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(el.textContent.replace(/^\\s+|\\s+$/g, "")).then(
        function(){ flash(btn, "ok", "已复制 ✓"); },
        function(){ legacy(btn, el); });
    } else { legacy(btn, el); }
  });
})();
</script>
</body>
</html>
""")
    return "".join(out)


def main(argv):
    if len(argv) != 2:
        print(__doc__.strip())
        return 2
    src, dst = argv
    if not os.path.exists(src):
        print("ERROR: 找不到答题数据 %s" % src, file=sys.stderr)
        return 2
    with open(src, encoding="utf-8") as f:
        data = json.load(f)
    validate(data)
    parent = os.path.dirname(os.path.abspath(dst))
    if parent and not os.path.isdir(parent):
        os.makedirs(parent, exist_ok=True)
    with open(dst, "w", encoding="utf-8") as f:
        f.write(render(data))
    boxes = sum(1 if "remark" in x else 2 for x in data["dims"])
    chars = sum(len(x.get("remark", "")) + len(x.get("left", {}).get("remark", ""))
                + len(x.get("right", {}).get("remark", "")) for x in data["dims"])
    print("ok %s：%d 个维度、%d 个备注框、%d 字备注" % (dst, len(data["dims"]), boxes, chars))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
