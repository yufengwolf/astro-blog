#!/usr/bin/env python3
"""import_chinese_star_names.py — 从底库 v5 全量中文星名源生成 docs/data/asterism_zh.json。

上游（astro-catalog-db/data/raw/v5）：
  - d3-celestial starnames.cn.json：3056 条 HIP → 中文星名 + 拜耳命名 + 同名消歧括注 [X宿]
  - Stellarium star_names.zh_CN.fab：3230 条，按「###四象/三垣 / #星官」分组，含增星与别名

输出保持既有 schema（_meta + stars[hip] = {name, desig, ...}），并新增消歧元数据：
  - asterism：所属星官（Stellarium fab 的 # 节，或由中文星名剥离序号推得）
  - section：Stellarium fab 的 ### 节（四象 / 三垣 / 近南极天区）
  - bracket：d3 的同名消歧括注（如「毕宿」「太微垣」），去括号后存纯值
  - aliases：同星异名列表（如北极一 / 太子）

用法：python scripts/import_chinese_star_names.py [--check]
"""
import argparse
import json
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
V5 = ROOT.parent / "astro-catalog-db" / "data" / "raw" / "v5"
OUT = ROOT / "docs" / "data" / "asterism_zh.json"

NUM = r"[一二三四五六七八九十百]+"
NAME_RE = re.compile(r"^(?P<core>.+?)(?:增(?P<add>" + NUM + r")|(?P<ord>" + NUM + r"))?$")
FAB_RE = re.compile(r'^(\d+)\|_\("([^"]+)"\)')


def parse_fab(path):
    """返回 {hip: [{'name','section','asterism'}]}。"""
    section = asterism = None
    rows = defaultdict(list)
    for raw in path.read_text(encoding="utf-8").splitlines():
        ln = raw.strip()
        if ln.startswith("###"):
            section, asterism = ln[3:].strip(), None
        elif ln.startswith("#"):
            asterism = ln[1:].strip()
        elif FAB_RE.match(ln):
            hip, name = FAB_RE.match(ln).groups()
            rows[int(hip)].append({
                "name": name.strip("*"),
                "section": section,
                "asterism": asterism,
            })
    return rows


def split_zh_name(name):
    """「柱一[毕宿]*」→ ('柱一', '毕宿')；无括注时 bracket=None。"""
    bracket = None
    m = re.search(r"\[([^\]]+)\]", name)
    if m:
        bracket = m.group(1)
        name = name[:m.start()] + name[m.end():]
    return name.strip("*").strip(), bracket


def core_of(name):
    """剥离末尾序号/增星序号，得星官基名。"""
    m = NAME_RE.fullmatch(name)
    return m.group("core") if m else name


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    d3 = json.loads((V5 / "starnames.cn.json").read_text(encoding="utf-8"))
    fab = parse_fab(V5 / "star_names.zh_CN.fab")
    stars = {}

    for hip_s, val in d3.items():
        hip = int(hip_s)
        name, bracket = split_zh_name(val["name"])
        rec = {"name": name}
        for k in ("desig", "en", "pinyin"):
            if val.get(k):
                rec[k] = val[k]
        if bracket:
            rec["bracket"] = bracket
        frows = fab.get(hip, [])
        if frows:
            rec["asterism"] = frows[0]["asterism"]
            rec["section"] = frows[0]["section"]
            aliases = sorted({r["name"] for r in frows if r["name"] != name})
            if aliases:
                rec["aliases"] = aliases
        else:
            rec["asterism"] = core_of(name)
        stars[hip] = rec

    # fab 中 d3 未收的 HIP（补入，尽量保留星官/分组信息）
    for hip, frows in fab.items():
        if hip in stars:
            continue
        names = [r["name"] for r in frows]
        primary = next((n for n in names if re.search(NUM + r"$", n)), names[0])
        rec = {"name": primary, "asterism": frows[0]["asterism"], "section": frows[0]["section"]}
        others = sorted({n for n in names if n != primary})
        if others:
            rec["aliases"] = others
        stars[hip] = rec

    stars = {str(k): stars[k] for k in sorted(stars)}
    payload = {
        "_meta": {
            "description": "中国传统星官名（按 HIP 精确索引，全量）",
            "source": "astro-catalog-db/data/raw/v5：d3-celestial starnames.cn.json（3056 条）"
                      " ∪ Stellarium skycultures/chinese star_names.zh_CN.fab（3230 条）",
            "count": len(stars),
            "policy": "中文优先显示星官名；同名星官以 bracket（d3 括注）与 asterism/section"
                      "（Stellarium 星官分组）消歧；aliases 保存同星异名。",
        },
        "stars": stars,
    }
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    if args.check:
        old = OUT.read_text(encoding="utf-8") if OUT.exists() else ""
        if old != text:
            raise SystemExit("asterism_zh.json 不同步，请运行 python scripts/import_chinese_star_names.py")
        print(f"OK  asterism_zh.json 同步（{len(stars)} 条）")
        return
    OUT.write_text(text, encoding="utf-8")
    print(f"OK  {OUT.name}：{len(stars)} 条（d3 {len(d3)} + fab 独有 {len(stars) - len(d3)}）")


if __name__ == "__main__":
    main()
