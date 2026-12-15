# -*- coding: utf-8 -*-
"""把《高性价比人生指南》指定的节，渲染成一个自包含的单文件 HTML 阅读页。

用法：
    python build.py                      # 默认第 1、2、16 节
    python build.py 1 2 16 3             # 指定任意节号（按给定顺序渲染）
    python build.py all                  # 全部节（用于线上站点）
    python build.py all -o index.html    # 指定输出文件名
    python build.py all --repo /path/to/HowToLiveBetter

源目录也可用环境变量 HLTB_REPO 覆盖（供 GitHub Actions 使用，优先级低于 --repo）。
产物默认与脚本同目录，单个 .html，无任何外部依赖，双击即可打开、可离线读。

数字与标签的口径完全照抄仓库 tools/sync-stats.ps1 与 index.html 的 COST_W / e.ratio：
仓库改了那两行，这里也要同步改，否则性价比档会和官方检索页对不上。
"""

import argparse
import html
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
JP_DIR = HERE / "japan"   # 日本版叠加层：japan/NN-*.md 与 japan/glossary.tsv


def parse_args():
    ap = argparse.ArgumentParser(description="生成《高性价比人生指南》单文件阅读页")
    ap.add_argument("sections", nargs="*", help="节号；或 all 表示全部节")
    ap.add_argument("-o", "--out", default=None, help="输出文件名（默认按节号自动命名）")
    ap.add_argument("--repo", default=None, help="上游仓库目录（默认 D:\\Agent\\HowToLiveBetter）")
    return ap.parse_args()


ARGS = parse_args()
REPO = Path(ARGS.repo or os.environ.get("HLTB_REPO") or r"D:\Agent\HowToLiveBetter")

UPSTREAM = "https://github.com/eternity4719/HowToLiveBetter"


def avail_sections():
    """扫描 book/ 目录，得到实际存在的节号。"""
    return sorted(int(p.name[:2]) for p in REPO.glob("book/[0-9][0-9]-*.md"))


ALL = avail_sections()
if not ALL:
    raise SystemExit("在 %s 下找不到 book/NN-*.md，请用 --repo 指定正确的仓库目录" % REPO)

if ARGS.sections:
    if any(a.lower() == "all" for a in ARGS.sections):
        SECTIONS = ALL
    else:
        SECTIONS = [int(a) for a in ARGS.sections]
else:
    SECTIONS = [n for n in (1, 2, 16) if n in ALL]

SCOPE = ("全书 %d 节" % len(ALL)) if SECTIONS == ALL else ("第 %s 节" % "、".join(str(n) for n in SECTIONS))

# 成本权重与档位规则，抄自 index.html 的 COST_W 与 e.ratio 两行
COST_W = {
    "钱": {"0": 0, "少": 1, "多": 2},
    "时间": {"少": 0, "中": 1, "多": 2},
    "毅力": {"否": 0, "些": 1, "是": 2},
}
RATIO_ORDER = {"极高": 0, "高": 1, "一般": 2}


def find_file(n):
    hits = sorted(REPO.glob("book/%02d-*.md" % n))
    if not hits:
        raise SystemExit("找不到第 %d 节" % n)
    return hits[0]


def parse(path):
    lines = path.read_text(encoding="utf-8").split("\n")
    title, intro, entries, cur = "", [], [], None
    for ln in lines:
        m = re.match(r"^#\s+(.*)$", ln)
        if m and not title:
            title = m.group(1).strip()
            continue
        m = re.match(r"^###\s+(\d+)\.\s*(.*)$", ln)
        if m:
            cur = {"no": int(m.group(1)), "title": m.group(2).strip(),
                   "tags_raw": None, "fields": {}, "last": None}
            entries.append(cur)
            continue
        if cur is None:
            if ln.strip() and not ln.startswith("["):
                intro.append(ln.strip())
            continue
        mt = re.match(r"^<!--\s*成本标签:\s*(.*?)\s*-->", ln)
        if mt:
            cur["tags_raw"] = mt.group(1)
            continue
        mf = re.match(r"^-\s*(成本|说人话|收益|证据等级|来源|备注)：(.*)$", ln)
        if mf:
            cur["last"] = mf.group(1)
            cur["fields"][mf.group(1)] = mf.group(2).strip()
            continue
        if not ln.strip():
            cur["last"] = None
            continue
        if cur["last"]:
            cur["fields"][cur["last"]] += ln.strip()
    return title, intro, entries


def parse_tags(raw):
    if not raw:
        return {}
    return dict(re.findall(r"(钱|时间|毅力|收益|口径)=(\S+)", raw))


def ratio_of(t):
    try:
        cs = sum(COST_W[k][t[k]] for k in ("钱", "时间", "毅力"))
    except KeyError:
        return None
    lv = t.get("收益")
    if lv == "大":
        return "极高" if cs == 0 else ("高" if cs <= 2 else "一般")
    if lv == "中" and cs == 0:
        return "高"
    return "一般"


def inline(s):
    """把一小段 markdown 行内语法转成 HTML。先整体转义，再用占位符放链接。"""
    stash = []

    def mk(url, text=None):
        shown = text or url
        if len(shown) > 62:
            shown = shown[:59] + "…"
        stash.append('<a href="%s" target="_blank" rel="noopener">%s</a>' % (url, shown))
        return "\u0001%d\u0001" % (len(stash) - 1)

    s = html.escape(s, quote=False)
    s = re.sub(r"&lt;(https?://[^\s]+?)&gt;", lambda m: mk(m.group(1)), s)
    s = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", lambda m: mk(m.group(2), m.group(1)), s)
    s = re.sub(r"(?<![\w\"=])(https?://[^\s，。；）)]+)", lambda m: mk(m.group(1)), s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = s.replace("\\*", "*").replace("\\_", "_")
    s = re.sub("\u0001(\\d+)\u0001", lambda m: stash[int(m.group(1))], s)
    return s


def link_count(s):
    return len(re.findall(r"https?://", s or ""))


def source_rev():
    """取上游当前提交的短 hash 与日期。

    故意用上游 git 状态而不是构建时间：同样的源状态下重跑结果完全一致，
    产物可做字节级比对，方便确认「没改坏东西」。
    """
    try:
        p = subprocess.run(["git", "-C", str(REPO), "log", "-1", "--date=short",
                            "--format=%h|%cd"],
                           capture_output=True, text=True, encoding="utf-8", timeout=15)
        if p.returncode == 0 and "|" in (p.stdout or ""):
            h, d = p.stdout.strip().split("|", 1)
            return h.strip(), d.strip()
    except Exception:
        pass
    return "", ""


# ===================== 日本版叠加层 =====================
# 上游正文不动，japan/NN-*.md 按条覆盖。条目用「### 条号｜上游原标题」定位：
# 先按原标题精确匹配（上游插条、改号也不会错位），找不到再看条号，标题对不上就跳过并报警。
JP_STATUS = {
    "改写": ("jp", "🇯🇵 日本版"),
    "通用": ("uni", "🌏 通用"),
    "仅中国": ("cn", "🇨🇳 仅中国"),
    "待本地化": ("todo", "⏳ 待本地化"),
}
JP_FIELDS = ("状态", "标题", "说人话", "成本", "收益", "来源", "备注", "在日本怎么办", "在日本")

# 没写叠加条目时，用这些词粗判「正文里有中国特有的东西」→ 标待本地化；都没有就算通用。
# 只看标题和正文几栏，不看「来源」（健康类条目的来源常是国内指南，但结论各国通用）。
CN_MARK = re.compile(
    r"中国|国内|国务院|本省|省级|县级|市监|人社|医保|社保|公积金|户口|户籍|居委|社区卫生|派出所|"
    r"人民法院|检察院|民政|残联|卫健委|疾控|条例|民法典|刑法|治安管理|[0-9０-９千万]元|人民币|微信|支付宝|淘宝|"
    r"拼多多|抖音|京东|美团|12\d{3}|(?:打|拨|叫)\s*120|96110|学信网|征信|个税|编制|高考|中考|国考|考公")


def _norm(t):
    return re.sub(r"\s+", "", t or "")


def load_overlay(n):
    """读 japan/NN-*.md，返回 (节导语行列表, {条号: 条目})。没有文件就返回空。"""
    hits = sorted(JP_DIR.glob("%02d-*.md" % n)) + sorted(JP_DIR.glob("%02d.md" % n))
    if not hits:
        return [], {}
    intro, items, cur = [], {}, None
    for ln in hits[0].read_text(encoding="utf-8").split("\n"):
        m = re.match(r"^###\s+(\d+)\s*[｜|]\s*(.*)$", ln)
        if m:
            cur = {"no": int(m.group(1)), "orig": m.group(2).strip(), "f": {}, "last": None}
            items[cur["no"]] = cur
            continue
        if cur is None:
            if ln.strip() and not ln.startswith("#") and not ln.startswith("<!--"):
                intro.append(ln.strip())
            continue
        mf = re.match(r"^-\s*(%s)：(.*)$" % "|".join(JP_FIELDS), ln)
        if mf:
            key = "在日本" if mf.group(1) == "在日本怎么办" else mf.group(1)
            cur["last"] = key
            cur["f"][key] = mf.group(2).strip()
            continue
        if not ln.strip():
            cur["last"] = None
            continue
        if cur["last"]:
            cur["f"][cur["last"]] += ln.strip()
    for it in items.values():
        st = it["f"].get("状态")
        if st is not None and st not in JP_STATUS:
            print("[日本版] 第 %d 节第 %d 条的状态「%s」不认识" % (n, it["no"], st), file=sys.stderr)
    return intro, items


def match_overlay(entries, items, sec_no):
    """把叠加条目对到上游条目上，返回 {上游条号: 叠加条目}。"""
    by_title = {_norm(it["orig"]): it for it in items.values() if it["orig"]}
    used, out = set(), {}
    for e in entries:
        it = by_title.get(_norm(e["title"]))
        if it is None:
            cand = items.get(e["no"])
            if cand and not cand["orig"]:
                it = cand
            elif cand and cand["no"] not in used and _norm(cand["orig"]) not in {_norm(x["title"]) for x in entries}:
                print("[日本版] 第 %d 节第 %d 条：上游标题已变，叠加内容暂不套用，请复核\n    叠加：%s\n    上游：%s"
                      % (sec_no, e["no"], cand["orig"], e["title"]), file=sys.stderr)
                JP_WARN.append("%d-%d" % (sec_no, e["no"]))
        if it is not None:
            out[e["no"]] = it
            used.add(it["no"])
    for it in items.values():
        if it["no"] not in used and _norm(it["orig"]) not in {_norm(e["title"]) for e in entries}:
            print("[日本版] 第 %d 节叠加条目 %d（%s）在上游找不到了" % (sec_no, it["no"], it["orig"]), file=sys.stderr)
    return out


JP_WARN = []


def load_glossary():
    """japan/glossary.tsv：每行「中国词<TAB>日本对照[<TAB>正则]」。纯数字词按整号匹配（120 不会命中 1200）。"""
    p = JP_DIR / "glossary.tsv"
    out = []
    if not p.exists():
        return out
    for ln in p.read_text(encoding="utf-8").split("\n"):
        if not ln.strip() or ln.startswith("#") or "\t" not in ln:
            continue
        parts = [x.strip() for x in ln.split("\t")]
        term, hint = parts[0], parts[1]
        if len(parts) > 2 and parts[2]:
            pat = parts[2]          # 第三列可写正则，比如 120 只在「打 120」时才算急救电话
        elif term.isdigit():
            pat = r"(?<![\d#])%s(?!\d)" % re.escape(term)
        else:
            pat = re.escape(term)
        out.append((re.compile(pat), term, hint))
    return out


GLOSSARY = load_glossary()


def entry_text(e):
    f = e["fields"]
    return " ".join([e["title"]] + [f.get(k, "") for k in ("说人话", "成本", "收益", "备注")])


def glossary_hints(text):
    seen, out = set(), []
    for pat, term, hint in GLOSSARY:
        if hint in seen:
            continue
        if pat.search(text):
            seen.add(hint)
            out.append("%s → %s" % (term, hint))
    return out


def jp_status(e, ov):
    if ov:
        st = ov["f"].get("状态", "").strip()
        if st in JP_STATUS:
            return st
        return "改写" if ov["f"].get("说人话") else "通用"
    # 只看标题和「说人话」：这两栏是读者照着做的部分，收益/备注里的研究背景提到中国不算
    return "待本地化" if CN_MARK.search(e["title"] + " " + e["fields"].get("说人话", "")) else "通用"


CSS = r"""
*,*::before,*::after{box-sizing:border-box}
:root{
  --bg:#ffffff;--bg-alt:#f6f6f7;--bg-elv:#ffffff;--bg-mute:#f1f1f2;
  --divider:#e2e2e3;
  --t1:rgba(60,60,67,1);--t2:rgba(60,60,67,.78);--t3:rgba(60,60,67,.56);
  --brand-1:#3451b2;--brand-2:#3a5ccc;--brand-soft:rgba(100,108,255,.12);
  --green-1:#18794e;--green-soft:rgba(16,185,129,.13);
  --yellow-1:#915930;--yellow-soft:rgba(234,179,8,.15);
  --red-1:#b8272c;--red-soft:rgba(244,63,94,.12);
  --gray-1:#565a5f;--gray-soft:rgba(142,150,170,.15);
  --mark:rgba(234,179,8,.34);
  --font:ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,"PingFang SC","Hiragino Sans GB","Microsoft YaHei","Noto Sans SC",sans-serif;
  --mono:ui-monospace,"SF Mono",Menlo,Consolas,"Liberation Mono",monospace;
  --bar:56px;--side:296px;
}
[data-theme=dark]{
  --bg:#1b1b1f;--bg-alt:#161618;--bg-elv:#202127;--bg-mute:#2b2b2f;
  --divider:#2e2e32;
  --t1:rgba(255,255,245,.88);--t2:rgba(235,235,245,.62);--t3:rgba(235,235,245,.4);
  --brand-1:#a8b1ff;--brand-2:#c3c9ff;--brand-soft:rgba(100,108,255,.18);
  --green-1:#3dd68c;--green-soft:rgba(16,185,129,.16);
  --yellow-1:#f9b44e;--yellow-soft:rgba(234,179,8,.16);
  --red-1:#f66f81;--red-soft:rgba(244,63,94,.16);
  --gray-1:#a4a8ae;--gray-soft:rgba(142,150,170,.16);
  --mark:rgba(234,179,8,.3);
}
html{scroll-behavior:smooth;scroll-padding-top:calc(var(--bar) + 14px)}
body{margin:0;background:var(--bg);color:var(--t1);font:15px/1.75 var(--font);
  -webkit-font-smoothing:antialiased;-webkit-text-size-adjust:100%}
a{color:var(--brand-1);text-decoration:none}
a:hover{color:var(--brand-2);text-decoration:underline;text-underline-offset:2px}
mark{background:var(--mark);color:inherit;border-radius:2px;padding:0 1px}
strong{font-weight:600;color:var(--t1)}

/* min-height 用常量、不用 --bar：--bar 是 JS 实测回写的值，
   若拿它当 min-height，顶栏收起后会因为 min-height 还停在旧高度而缩不下去。 */
.bar{position:sticky;top:0;z-index:30;display:flex;flex-wrap:wrap;align-items:center;gap:10px;
  padding:0 18px;min-height:56px;background:var(--bg);border-bottom:1px solid var(--divider)}
.bar h1{font-size:15px;font-weight:600;margin:0;white-space:nowrap;min-width:0}
.bar h1 small{font-weight:400;font-size:12px;color:var(--t3);margin-left:8px}
.spacer{flex:1}
.search{position:relative;width:300px;max-width:42vw}
.search input{width:100%;height:34px;padding:0 30px 0 32px;border-radius:8px;border:1px solid var(--divider);
  background:var(--bg-alt);color:var(--t1);font:inherit;font-size:13px}
.search input:focus{outline:0;border-color:var(--brand-1);background:var(--bg-elv)}
.search svg{position:absolute;left:9px;top:50%;transform:translateY(-50%);width:15px;height:15px;
  fill:none;stroke:var(--t3);stroke-width:2;pointer-events:none}
.search kbd{position:absolute;right:8px;top:50%;transform:translateY(-50%);font:500 10px/1 var(--font);
  color:var(--t3);border:1px solid var(--divider);border-radius:4px;padding:2px 4px;background:var(--bg-elv)}
.btn{height:30px;padding:0 11px;border-radius:999px;border:1px solid var(--divider);background:var(--bg-elv);
  color:var(--t2);font:500 12px/1 var(--font);cursor:pointer;transition:all .18s;white-space:nowrap}
.btn:hover{border-color:var(--brand-2);color:var(--t1)}
.btn[aria-pressed=true]{background:var(--brand-soft);border-color:var(--brand-1);color:var(--brand-1)}
.count{font-size:12px;color:var(--t3);white-space:nowrap;font-variant-numeric:tabular-nums}
.jump{display:none;height:30px;max-width:38vw;padding:0 6px;border-radius:8px;border:1px solid var(--divider);
  background:var(--bg-elv);color:var(--t2);font:500 12px/1 var(--font)}

.shell{display:flex;align-items:flex-start}
.toc{position:sticky;top:var(--bar);flex:none;width:var(--side);height:calc(100vh - var(--bar));
  overflow-y:auto;padding:18px 14px 80px 18px;background:var(--bg-alt);border-right:1px solid var(--divider)}
.toc .gt{font-size:13px;font-weight:600;margin:0 0 6px;color:var(--t1);display:flex;justify-content:space-between;align-items:baseline}
.toc .gt small{font-weight:400;font-size:11px;color:var(--t3)}
.toc .grp{padding-bottom:14px;margin-bottom:14px;border-bottom:1px solid var(--divider)}
.toc .grp:last-child{border-bottom:0;margin-bottom:0}
.toc a{display:flex;gap:6px;align-items:baseline;padding:3px 6px;border-radius:6px;font-size:12.5px;
  line-height:1.5;color:var(--t2)}
.toc a:hover{background:var(--bg-elv);color:var(--t1);text-decoration:none}
.toc a.active{background:var(--brand-soft);color:var(--brand-1)}
.toc a i{font-style:normal;color:var(--t3);font-variant-numeric:tabular-nums;flex:none;min-width:16px;text-align:right}
.dot{width:6px;height:6px;border-radius:50%;flex:none;margin-top:6px}
.d0{background:var(--brand-1)}.d1{background:var(--green-1)}.d2{background:var(--t3)}

main{flex:1;min-width:0;padding:26px 40px 140px;max-width:940px}
section{margin-bottom:44px}
.sec-h{display:flex;align-items:baseline;gap:12px;padding-bottom:10px;border-bottom:2px solid var(--divider);margin-bottom:6px}
.sec-h h2{font-size:22px;font-weight:600;margin:0;letter-spacing:-.2px}
.sec-h .meta{font-size:12px;color:var(--t3);font-variant-numeric:tabular-nums}
.intro{color:var(--t2);font-size:14px;margin:12px 0 22px;padding-left:12px;border-left:2px solid var(--divider)}

.card{background:var(--bg-elv);border:1px solid var(--divider);border-radius:12px;padding:16px 18px 14px;margin-bottom:12px}
.chead{display:flex;gap:10px;align-items:flex-start}
.num{flex:none;min-width:24px;height:24px;padding:0 6px;border-radius:7px;background:var(--bg-mute);color:var(--t3);
  font:600 12px/24px var(--font);text-align:center;font-variant-numeric:tabular-nums}
.chead h3{margin:0;font-size:16px;font-weight:600;line-height:1.5;letter-spacing:-.1px}
.chips{display:flex;flex-wrap:wrap;gap:6px;margin:10px 0 12px 34px}
.badge{font:500 11px/1 var(--font);padding:4px 9px;border-radius:999px;border:1px solid transparent}
.gA{background:var(--green-soft);color:var(--green-1);border-color:var(--green-soft)}
.gB{background:var(--yellow-soft);color:var(--yellow-1);border-color:var(--yellow-soft)}
.gC{background:var(--gray-soft);color:var(--gray-1);border-color:var(--gray-soft)}
.r0{background:var(--brand-soft);color:var(--brand-1);border-color:var(--brand-soft)}
.r1{background:var(--green-soft);color:var(--green-1);border-color:var(--green-soft)}
.r2{background:var(--gray-soft);color:var(--gray-1);border-color:var(--gray-soft)}
.tag{font:400 11px/1 var(--font);padding:4px 9px;border-radius:999px;background:var(--bg-mute);color:var(--t3)}

.plain{margin:0 0 12px 34px;padding:10px 14px;background:var(--brand-soft);
  border-left:3px solid var(--brand-1);border-radius:0 8px 8px 0;font-size:15px;line-height:1.8;color:var(--t1)}
.fields{margin-left:34px}
.f{display:grid;grid-template-columns:52px 1fr;gap:10px;padding:7px 0;border-top:1px solid var(--divider);
  font-size:13.5px;line-height:1.75;color:var(--t2)}
.f b{font-weight:500;color:var(--t3);font-size:12.5px;padding-top:2px}
.f.note b{color:var(--yellow-1)}
.f>div{min-width:0;overflow-wrap:anywhere}
.src{margin:10px 0 0 34px;border-top:1px solid var(--divider);padding-top:8px}
.src summary{cursor:pointer;font-size:12.5px;color:var(--t3);list-style:none;user-select:none}
.src summary::-webkit-details-marker{display:none}
.src summary::before{content:"▸ ";color:var(--t3)}
.src[open] summary::before{content:"▾ "}
.src summary:hover{color:var(--brand-1)}
.src .sbody{font-size:12.5px;line-height:1.8;color:var(--t2);padding:8px 0 2px;word-break:break-word;overflow-wrap:anywhere}

body.plain-only .fields,body.plain-only .src{display:none}
.sjp{background:var(--red-soft);color:var(--red-1);border-color:var(--red-soft)}
.suni{background:var(--green-soft);color:var(--green-1);border-color:var(--green-soft)}
.scn{background:var(--yellow-soft);color:var(--yellow-1);border-color:var(--yellow-soft)}
.stodo{background:var(--gray-soft);color:var(--gray-1);border-color:var(--gray-soft)}
.jpbox{margin:0 0 12px 34px;padding:10px 14px;background:var(--red-soft);border-left:3px solid var(--red-1);
  border-radius:0 8px 8px 0;font-size:14.5px;line-height:1.8;color:var(--t1)}
.jpbox>b{display:block;font-size:12px;font-weight:600;color:var(--red-1);margin-bottom:2px}
.jpbox.hint{background:var(--bg-mute);border-left-color:var(--t3);font-size:13px;color:var(--t2)}
.jpbox.hint>b{color:var(--t3)}
.jpbox ul{margin:0;padding-left:18px}
.st-cn .plain,.st-cn .fields{opacity:.62}
.cnorig summary{color:var(--yellow-1)}
.intro.jpintro{border-left-color:var(--red-1);color:var(--t1)}
.hidden{display:none!important}

.empty{color:var(--t3);font-size:14px;padding:40px 0;text-align:center}
footer{color:var(--t3);font-size:12px;border-top:1px solid var(--divider);padding-top:14px;line-height:1.9}
footer a{color:var(--t2)}

#top{position:fixed;right:16px;bottom:16px;z-index:40;width:42px;height:42px;border-radius:50%;
  border:1px solid var(--divider);background:var(--bg-elv);color:var(--t2);cursor:pointer;
  font:400 17px/1 var(--font);box-shadow:0 2px 12px rgba(0,0,0,.14);
  opacity:0;pointer-events:none;transition:opacity .2s,color .18s}
#top.show{opacity:1;pointer-events:auto}
#top:hover{color:var(--brand-1);border-color:var(--brand-1)}

@media (max-width:1080px){
  .toc{display:none}
  .jump{display:block}
  main{padding:22px 22px 130px;max-width:none}
}
@media (max-width:820px){
  .bar{padding:8px 12px;gap:8px;min-height:0}
  /* 顶栏三行：① 标题+节号+明暗 ② 筛选按钮+计数 ③ 搜索（独占整行，手机上才好打字） */
  .bar h1{order:1;flex:1 1 120px;font-size:14px;overflow:hidden;text-overflow:ellipsis}
  .spacer{display:none}
  .jump{order:2}
  #theme{order:3}
  #f-all{order:4}#f-a{order:5}#f-plain{order:6}#f-jp{order:7}
  .count{order:8;margin-left:auto}
  .search{order:9;width:auto;max-width:none;flex:1 1 100%;margin-top:2px}
  .search input{height:34px}
  .search kbd{display:none}
  /* 向下滚动后收成一行（标题+搜索+明暗），把竖向空间还给正文；滚回顶部再展开 */
  body.compact .jump,body.compact #f-all,body.compact #f-a,
  body.compact #f-plain,body.compact #f-jp,body.compact .count{display:none}
  body.compact .search{order:2;flex:1 1 120px;margin-top:0}
  body.compact #theme{order:3}
  main{padding:16px 13px 110px}
  .sec-h h2{font-size:19px}
  .card{padding:14px 14px 12px;border-radius:10px;margin-bottom:10px}
  .chead h3{font-size:15px}
  .plain{font-size:14.5px;padding:9px 12px}
  .f{font-size:13px;grid-template-columns:44px 1fr;gap:8px}
  .intro{font-size:13.5px;margin:10px 0 18px}
}
@media (max-width:520px){
  .bar h1 small{display:none}
  .chips,.plain,.fields,.src,.jpbox{margin-left:0}
  .num{min-width:22px;height:22px;font-size:11px;line-height:22px}
}
/* 320-380px 的窄屏：按钮和节号下拉都收紧，否则顶栏会被挤到多占一到两行 */
@media (max-width:380px){
  .btn{padding:0 8px;font-size:11px}
  .bar h1{flex:1 1 90px;font-size:13px}
  .jump{max-width:32vw}
}
@media print{
  .bar,.toc,#top{display:none}
  main{max-width:none;padding:0}
  .card{break-inside:avoid;border-color:#ccc}
  .src .sbody{display:block}
  body{font-size:11pt}
}
"""


def _rows(f, keys=("成本", "收益")):
    rows = []
    for k in keys:
        if f.get(k):
            rows.append('<div class="f"><b>%s</b><div>%s</div></div>' % (k, inline(f[k])))
    if f.get("备注"):
        rows.append('<div class="f note"><b>备注</b><div>%s</div></div>' % inline(f["备注"]))
    return rows


def _src(label, src):
    if not src:
        return ""
    n = link_count(src)
    return ('<details class="src"><summary>%s%s</summary><div class="sbody">%s</div></details>'
            % (label, "（%d 条链接）" % n if n else "", inline(src)))


def render_entry(e, sec_no, ov=None):
    """渲染一条。ov 是日本版叠加条目（可能为 None）。返回 (html, 状态, 显示用标题)。"""
    t = parse_tags(e["tags_raw"])
    f = e["fields"]
    o = ov["f"] if ov else {}
    st = jp_status(e, ov)
    code, label = JP_STATUS[st]
    grade = (f.get("证据等级") or "?").strip()[:1]
    ratio = ratio_of(t)
    chips = ['<span class="badge s%s">%s</span>' % (code, label)]
    gcls = {"A": "gA", "B": "gB", "C": "gC"}.get(grade, "gC")
    chips.append('<span class="badge %s" title="证据等级沿用原书，指原书引用的文献">%s 级</span>' % (gcls, grade))
    if ratio:
        chips.append('<span class="badge r%d">性价比 %s</span>' % (RATIO_ORDER[ratio], ratio))
    for k in ("口径",):
        if t.get(k):
            chips.append('<span class="tag">%s %s</span>' % (k, t[k]))
    for k in ("钱", "时间", "毅力"):
        if t.get(k):
            chips.append('<span class="tag">%s %s</span>' % (k, t[k]))
    if t.get("收益"):
        chips.append('<span class="tag">收益 %s</span>' % t["收益"])

    title = e["title"]
    jp_html = ""
    if st == "改写":
        title = o.get("标题") or e["title"]
        plain = o.get("说人话") or f.get("说人话", "")
        rows = _rows(o)
        if o.get("在日本"):
            jp_html = '<div class="jpbox"><b>在日本</b>%s</div>' % inline(o["在日本"])
        cn_rows = []
        for k in ("说人话", "成本", "收益", "备注", "来源"):
            if f.get(k):
                cn_rows.append('<div class="f"><b>%s</b><div>%s</div></div>' % (k, inline(f[k])))
        tail = (_src("日本来源", o.get("来源", "")) +
                '<details class="src cnorig"><summary>中国原文：%s</summary><div class="sbody">%s</div></details>'
                % (inline(e["title"]), "".join(cn_rows)))
        body = '<p class="plain">%s</p>%s<div class="fields">%s</div>%s' % (
            inline(plain), jp_html, "".join(rows), tail)
    else:
        if o.get("在日本"):
            jp_html = '<div class="jpbox"><b>%s</b>%s</div>' % (
                "在日本怎么办" if st == "仅中国" else "在日本", inline(o["在日本"]))
        hints = glossary_hints(entry_text(e))
        if hints:
            jp_html += ('<div class="jpbox hint"><b>日本对照（自动）</b><ul>%s</ul></div>'
                        % "".join("<li>%s</li>" % inline(h) for h in hints))
        rows = _rows(f)
        src = _src("来源", f.get("来源", "")) + _src("日本来源", o.get("来源", ""))
        if st == "仅中国":
            body = '%s<p class="plain">%s</p><div class="fields">%s</div>%s' % (
                jp_html, inline(f.get("说人话", "")), "".join(rows), src)
        else:
            body = '<p class="plain">%s</p>%s<div class="fields">%s</div>%s' % (
                inline(f.get("说人话", "")), jp_html, "".join(rows), src)

    html_ = ('<article class="card st-%s" id="s%d-%d" data-grade="%s" data-ratio="%s" data-jp="%s">'
             '<div class="chead"><span class="num">%d</span><h3>%s</h3></div>'
             '<div class="chips">%s</div>%s</article>') % (
        code, sec_no, e["no"], grade, ratio or "-", code, e["no"], inline(title), "".join(chips), body)
    return html_, st, title


JS = r"""
const cards=[...document.querySelectorAll('.card')];
const secs=[...document.querySelectorAll('section')];
const bar=document.querySelector('.bar');
const q=document.getElementById('q');
const cnt=document.getElementById('cnt');
const jump=document.getElementById('jump');
const fAll=document.getElementById('f-all');
const fA=document.getElementById('f-a');
const fP=document.getElementById('f-plain');
const fJ=document.getElementById('f-jp');
let hideCN=false;
const themeBtn=document.getElementById('theme');
const topBtn=document.getElementById('top');
let grade=null, plainOnly=false;

/* 顶栏高度会随换行变化，交给 JS 实测，锚点跳转才不会被顶栏盖住 */
function syncBar(){
  const h=Math.round(bar.getBoundingClientRect().height);
  document.documentElement.style.setProperty('--bar', h+'px');
}

function clearMarks(root){
  const ms=[...root.querySelectorAll('mark')];
  ms.forEach(m=>m.replaceWith(document.createTextNode(m.textContent)));
  if(ms.length) root.normalize();
}
function markAll(root,term){
  if(!term) return;
  const w=document.createTreeWalker(root,NodeFilter.SHOW_TEXT,{acceptNode(n){
    if(!n.nodeValue.trim()) return NodeFilter.FILTER_REJECT;
    const p=n.parentElement;
    if(!p) return NodeFilter.FILTER_REJECT;
    if(p.closest('script,style,mark,a')) return NodeFilter.FILTER_REJECT;
    return NodeFilter.FILTER_ACCEPT;
  }});
  const nodes=[]; while(w.nextNode()) nodes.push(w.currentNode);
  const t=term.toLowerCase();
  nodes.forEach(n=>{
    const raw=n.nodeValue.toLowerCase();
    if(raw.indexOf(t)<0) return;
    const frag=document.createDocumentFragment();
    let i=raw.indexOf(t), last=0;
    while(i>=0){
      frag.appendChild(document.createTextNode(n.nodeValue.slice(last,i)));
      const m=document.createElement('mark');
      m.textContent=n.nodeValue.slice(i,i+t.length);
      frag.appendChild(m);
      last=i+t.length; i=raw.indexOf(t,last);
    }
    frag.appendChild(document.createTextNode(n.nodeValue.slice(last)));
    n.replaceWith(frag);
  });
}
function apply(){
  const term=q.value.trim().toLowerCase();
  clearMarks(document.querySelector('main'));
  let shown=0;
  cards.forEach(c=>{
    let ok=true;
    if(grade && c.dataset.grade!==grade) ok=false;
    if(ok && hideCN && c.dataset.jp==='cn') ok=false;
    if(ok && term && !c.textContent.toLowerCase().includes(term)) ok=false;
    c.classList.toggle('hidden',!ok);
    if(ok) shown++;
  });
  secs.forEach(s=>{
    const n=s.querySelectorAll('.card:not(.hidden)').length;
    s.classList.toggle('hidden',n===0);
    if(jump){
      const o=jump.querySelector('option[value="'+s.id+'"]');
      if(o) o.disabled=(n===0);
    }
  });
  document.getElementById('empty').classList.toggle('hidden',shown>0);
  cnt.textContent=shown+' / '+cards.length+' 条';
  if(term) markAll(document.querySelector('main'),term);
  document.querySelectorAll('.toc a').forEach(a=>{
    const el=document.getElementById(a.getAttribute('href').slice(1));
    a.classList.toggle('hidden',!el||el.classList.contains('hidden'));
  });
}
let timer=null;
q.addEventListener('input',()=>{clearTimeout(timer);timer=setTimeout(apply,90);});
function setMode(mode){
  grade=(mode==='A')?'A':null;
  plainOnly=(mode==='plain');
  document.body.classList.toggle('plain-only',plainOnly);
  const map={'all':fAll,'A':fA,'plain':fP};
  Object.keys(map).forEach(k=>map[k].setAttribute('aria-pressed',String(k===mode)));
  apply();
}
fAll.onclick=()=>setMode('all');
fA.onclick=()=>setMode('A');
fP.onclick=()=>setMode('plain');
fJ.onclick=()=>{hideCN=!hideCN;fJ.setAttribute('aria-pressed',String(hideCN));apply();};
fAll.setAttribute('aria-pressed','true');

if(jump){
  jump.addEventListener('change',()=>{
    const el=document.getElementById(jump.value);
    if(el) el.scrollIntoView({block:'start'});
  });
}
themeBtn.onclick=()=>{
  const cur=document.documentElement.getAttribute('data-theme')==='dark'?'light':'dark';
  document.documentElement.setAttribute('data-theme',cur);
  try{localStorage.setItem('hltb-theme',cur);}catch(e){}
};
try{
  const t=localStorage.getItem('hltb-theme');
  if(t) document.documentElement.setAttribute('data-theme',t);
  else if(window.matchMedia&&window.matchMedia('(prefers-color-scheme: dark)').matches)
    document.documentElement.setAttribute('data-theme','dark');
}catch(e){}
document.addEventListener('keydown',e=>{
  if(e.key==='/'&&document.activeElement!==q&&!/^(INPUT|SELECT|TEXTAREA)$/.test(document.activeElement.tagName)){
    e.preventDefault();q.focus();
  }
  if(e.key==='Escape'&&document.activeElement===q){q.value='';apply();q.blur();}
});
topBtn.onclick=()=>window.scrollTo({top:0,behavior:'smooth'});
/* 滚动状态：① 顶栏收起（手机）② 回到顶部按钮出现。
   用 rAF 节流，避免滚动时每帧都跑；阈值留迟滞区间，防止在临界点来回抖动。 */
let compact=false, ticking=false;
function onScroll(){
  const y=window.scrollY;
  const want = compact ? (y>200) : (y>420);
  if(want!==compact){compact=want;document.body.classList.toggle('compact',compact);syncBar();}
  topBtn.classList.toggle('show',y>900);
}
addEventListener('scroll',()=>{
  if(ticking) return;
  ticking=true;
  requestAnimationFrame(()=>{ticking=false;onScroll();});
},{passive:true});
addEventListener('resize',syncBar);
if(document.fonts&&document.fonts.ready) document.fonts.ready.then(syncBar);
syncBar();

const links=[...document.querySelectorAll('.toc a')];
const io=new IntersectionObserver(es=>{
  es.forEach(e=>{ if(e.isIntersecting){
    if(e.target.classList.contains('card'))
      links.forEach(a=>a.classList.toggle('active',a.getAttribute('href')==='#'+e.target.id));
    else if(jump && e.target.tagName==='SECTION')
      jump.value=e.target.id;
  }});
},{rootMargin:'-70px 0px -75% 0px'});
cards.forEach(c=>io.observe(c));
if(jump) secs.forEach(s=>io.observe(s));
"""


def main():
    sec_toc = []
    sec_html = []
    jump_opts = []
    total = 0
    grade_cnt = {"A": 0, "B": 0, "C": 0}
    link_total = 0

    jp_cnt = {k: 0 for k in JP_STATUS}

    for n in SECTIONS:
        p = find_file(n)
        title, intro, entries = parse(p)
        jp_intro, jp_items = load_overlay(n)
        ov_map = match_overlay(entries, jp_items, n)
        cards = []
        links = []
        sec_jp = 0
        for e in entries:
            g = (e["fields"].get("证据等级") or "?").strip()[:1]
            if g in grade_cnt:
                grade_cnt[g] += 1
            total += 1
            link_total += link_count(e["fields"].get("来源", "")) + link_count(e["fields"].get("备注", ""))
            card, st, shown_title = render_entry(e, n, ov_map.get(e["no"]))
            cards.append(card)
            jp_cnt[st] += 1
            if st == "改写":
                sec_jp += 1
            r = ratio_of(parse_tags(e["tags_raw"]))
            short = shown_title if len(shown_title) <= 34 else shown_title[:33] + "…"
            links.append('<a href="#s%d-%d" title="%s"><span class="dot d%d"></span>'
                         '<i>%d</i><span>%s</span></a>'
                         % (n, e["no"], html.escape(shown_title, quote=True),
                            RATIO_ORDER.get(r, 2), e["no"], html.escape(short)))
        sec_toc.append('<div class="grp"><div class="gt">%s<small>%d 条</small></div>%s</div>'
                       % (inline(title), len(entries), "".join(links)))
        sec_html.append(
            '<section id="sec%d"><div class="sec-h"><h2>%s</h2>'
            '<span class="meta">%d 条 · 日本版 %d</span></div>%s%s%s</section>'
            % (n, inline(title), len(entries), sec_jp,
               ('<p class="intro jpintro">🇯🇵 %s</p>' % inline(" ".join(jp_intro))) if jp_intro else "",
               ('<p class="intro">%s</p>' % inline(" ".join(intro))) if intro else "",
               "".join(cards)))
        jump_opts.append('<option value="sec%d">%s</option>' % (n, html.escape(title)))

    rev, rev_date = source_rev()

    head = ('<!DOCTYPE html><html lang="zh-CN" data-theme="light"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">'
            '<meta name="color-scheme" content="light dark">'
            '<meta name="theme-color" media="(prefers-color-scheme: light)" content="#ffffff">'
            '<meta name="theme-color" media="(prefers-color-scheme: dark)" content="#1b1b1f">'
            '<meta name="description" content="《高性价比人生指南》日本生活版，%s，共 %d 条建议，'
            '中国特有的制度、平台和电话换成日本对应的做法。单文件、零依赖、可离线阅读。">'
            '<title>高性价比人生指南 · 日本生活版 · %s</title><style>%s</style></head><body>'
            % (SCOPE, total, SCOPE, CSS))

    bar = ('<header class="bar"><h1>高性价比人生指南 · 日本版<small>%s</small></h1>'
           '<select class="jump" id="jump" aria-label="跳转到某一节">%s</select>'
           '<div class="spacer"></div>'
           '<button class="btn" id="f-all">全部</button>'
           '<button class="btn" id="f-a">只看 A 级</button>'
           '<button class="btn" id="f-plain">只看说人话</button>'
           '<button class="btn" id="f-jp" title="隐藏只在中国适用的条目">隐藏仅中国</button>'
           '<div class="search"><svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="7"/>'
           '<path d="M20 20l-3.5-3.5"/></svg>'
           '<input id="q" type="search" placeholder="搜索标题、说人话、收益…" autocomplete="off">'
           '<kbd>/</kbd></div>'
           '<span class="count" id="cnt">%d / %d 条</span>'
           '<button class="btn" id="theme">明/暗</button></header>' % (
               SCOPE, "".join(jump_opts), total, total))

    src_line = '数据来源：<a href="%s" target="_blank" rel="noopener">eternity4719/HowToLiveBetter</a>' % UPSTREAM
    src_line += '（Unlicense，公有领域）'
    if rev:
        src_line += '，数据截至 <span style="font-family:var(--mono)">%s</span>%s' % (
            rev, '（%s）' % rev_date if rev_date else '')

    footer = ('<footer>%s。<br>'
              '日本版：🇯🇵 已改写 %d 条、🌏 通用 %d 条、🇨🇳 仅中国 %d 条、⏳ 待本地化 %d 条。'
              '改写条目的「中国原文」折叠在卡片底部；日本制度和金额以官方最新公布为准，'
              '涉及健康的问题必要时请咨询医生或药剂师。<br>'
              '原书「说人话」「收益」等栏目为原文摘录；本页共 %d 条，'
              'A 级 %d 条、B 级 %d 条、C 级 %d 条，含 %d 条文献外链。<br>'
              '单文件自包含，不引用任何外部资源（正文中的文献链接除外），可离线阅读。'
              '由 build.py 生成。</footer>'
              % (src_line, jp_cnt["改写"], jp_cnt["通用"], jp_cnt["仅中国"], jp_cnt["待本地化"],
                 total, grade_cnt["A"], grade_cnt["B"], grade_cnt["C"], link_total))

    shell = ('<div class="shell"><aside class="toc">%s</aside><main>%s'
             '<div class="empty hidden" id="empty">没有匹配的条目</div>%s'
             '</main></div>'
             '<button id="top" title="回到顶部" aria-label="回到顶部">↑</button>'
             % ("".join(sec_toc), "".join(sec_html), footer))

    # 注意：JS 字符串只含脚本体，<script> 开合标签在这里拼。
    # 之前漏了开标签，导致整段 JS 被当纯文本渲染在页面底部、脚本从未执行。
    out = head + bar + shell + "<script>" + JS + "</script></body></html>"

    if ARGS.out:
        name = Path(ARGS.out)
        if not name.is_absolute():
            name = HERE / name
    else:
        name = HERE / ("高性价比人生指南_%s.html" % "_".join("第%d节" % n for n in SECTIONS))

    name.write_text(out, encoding="utf-8")
    print("范围 %s ｜ 节数 %d ｜ 条目 %d ｜ A %d B %d C %d ｜ 外链 %d"
          % (SCOPE, len(SECTIONS), total, grade_cnt["A"], grade_cnt["B"], grade_cnt["C"], link_total))
    print("日本版 ｜ 改写 %d ｜ 通用 %d ｜ 仅中国 %d ｜ 待本地化 %d ｜ 标题对不上待复核 %d"
          % (jp_cnt["改写"], jp_cnt["通用"], jp_cnt["仅中国"], jp_cnt["待本地化"], len(JP_WARN)))
    print("输出：%s  (%d 字节)" % (name, len(out.encode("utf-8"))))


if __name__ == "__main__":
    main()
