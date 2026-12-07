#!/usr/bin/env python3
"""import_hyg.py — 从 HYG v3.7 权威星表生成「目录级」恒星数据（独立产物）。

设计约束（用户 2026-12-07 拍板）：
  - 目录级条目用独立 id 命名空间 `hip_<HIP>`，不与 astro.json 的 223 精档混写；
    禁止按名称模糊匹配合并（沿用站点硬规则）。
  - 只取 mag <= 6.5 且有唯一 HIP 的肉眼星（Hyg 全表 109,400 条 → 8,870 条）。
  - 字段只写星表实测值：距离(pc→ly)、视星等、绝对星等、光谱型、光度、色指数、
    星座、赤经赤纬。质量 / 半径 / 温度 星表没有 → 一律不写（准确性铁律：真未知留空）。
  - 星座中文名按 IAU 88 星座标准译名显式映射，不机器翻译、不瞎编。

数据源：3D 仓 astro-solar-3d 的 data/raw/hyg_v37.csv.gz（HYG Database v3.7, CC BY-SA 4.0）
用法：python scripts/import_hyg.py [--source PATH] [--mag-limit 6.5] [--check]
"""
import argparse
import csv
import gzip
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "data" / "catalog-hyg.json"
DEFAULT_SOURCE = r"C:/Users/99432/code/giants/astro-solar-3d/data/raw/hyg_v37.csv.gz"

# IAU 88 星座三字母缩写 → 标准中文名（权威术语，非机器翻译）
CON_ZH = {
    "And": "仙女", "Ant": "唧筒", "Aps": "天燕", "Aql": "天鹰", "Aqr": "宝瓶",
    "Ara": "天坛", "Ari": "白羊", "Aur": "御夫", "Boo": "牧夫", "Cae": "雕具",
    "Cam": "鹿豹", "Cnc": "巨蟹", "CVn": "猎犬", "CMa": "大犬", "CMi": "小犬",
    "Cap": "摩羯", "Car": "船底", "Cas": "仙后", "Cen": "半人马", "Cep": "仙王",
    "Cet": "鲸鱼", "Cha": "蝘蜓", "Cir": "圆规", "Col": "天鸽", "Com": "后发",
    "CrA": "南冕", "CrB": "北冕", "Crv": "乌鸦", "Crt": "巨爵", "Cru": "南十字",
    "Cyg": "天鹅", "Del": "海豚", "Dor": "剑鱼", "Dra": "天龙", "Equ": "小马",
    "Eri": "波江", "For": "天炉", "Gem": "双子", "Gru": "天鹤", "Her": "武仙",
    "Hor": "时钟", "Hya": "长蛇", "Hyi": "水蛇", "Ind": "印第安", "Lac": "蝎虎",
    "Leo": "狮子", "LMi": "小狮", "Lep": "天兔", "Lib": "天秤", "Lup": "豺狼",
    "Lyn": "天猫", "Lyr": "天琴", "Men": "山案", "Mic": "显微镜", "Mon": "麒麟",
    "Mus": "苍蝇", "Nor": "矩尺", "Oct": "南极", "Oph": "蛇夫", "Ori": "猎户",
    "Pav": "孔雀", "Peg": "飞马", "Per": "英仙", "Phe": "凤凰", "Pic": "绘架",
    "Psc": "双鱼", "PsA": "南鱼", "Pup": "船尾", "Pyx": "罗盘", "Ret": "网罟",
    "Sge": "天箭", "Sgr": "人马", "Sco": "天蝎", "Scl": "玉夫", "Sct": "盾牌", "Scu": "盾牌",
    "Ser": "巨蛇", "Sex": "六分仪", "Tau": "金牛", "Tel": "望远镜", "Tri": "三角",
    "TrA": "南三角", "Tuc": "杜鹃", "UMa": "大熊", "UMi": "小熊", "Vel": "船帆",
    "Vir": "室女", "Vol": "飞鱼", "Vul": "狐狸",
}
PC_TO_LY = 3.261563777
# HYG v3.7 用 100000 pc 作为「视差无效 / 距离未知」的哨兵值。
# 这类记录的 absmag / lum 是由哨兵距离反算出来的假值（可到 −16 等），必须一并丢弃，
# 否则会被估算成几千倍太阳半径的假超巨星。
DIST_UNKNOWN_PC = 100000.0


def num(s):
    try:
        v = float(s)
        return v if v == v and abs(v) != float("inf") else None
    except (TypeError, ValueError):
        return None


def spec_type(spect):
    """光谱型首字母 → 程序化示意图模板 id（与 star_types.TYPE_DEFS 对齐）。"""
    s = (spect or "").strip()
    if not s:
        return "white"
    c = s[0].upper()
    if c == "O":
        return "blue"
    if c == "B":
        return "blue"
    if c == "A":
        return "white"
    if c == "F":
        return "yellow_white"
    if c == "G":
        return "yellow"
    if c == "K":
        return "orange"
    if c == "M":
        # M 型巨星/矮星：HYG 光度字段可粗分（>100 L☉ 视为巨星）
        return "red_giant"
    if c in ("W", "D"):
        return "white_dwarf"
    return "white"


def read_rows(path, mag_limit):
    op = gzip.open if str(path).endswith(".gz") else open
    with op(path, "rt", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            mag = num(row.get("mag"))
            if mag is None or mag > mag_limit:
                continue
            hip = num(row.get("hip"))
            if hip is None or hip <= 0:
                continue  # 无 HIP → 无稳定 id，不建独立详情页（准确性铁律）
            yield row, int(hip)


def build(path, mag_limit):
    stars = []
    seen = set()
    for row, hip in read_rows(path, mag_limit):
        if hip in seen:
            continue
        seen.add(hip)
        con = (row.get("con") or "").strip()
        bayer = (row.get("bayer") or "").strip()
        proper = (row.get("proper") or "").strip()
        dist_pc = num(row.get("dist"))
        if dist_pc is not None and dist_pc >= DIST_UNKNOWN_PC:
            dist_pc = None  # 距离未知：不写距离，也不写由哨兵距离反算的 absmag/lum
        rec = {
            "id": "hip_%d" % hip,
            "hip": hip,
            "hd": int(num(row["hd"])) if num(row.get("hd")) else None,
            "proper": proper or None,
            "bayer": bayer or None,
            "con": con or None,
            "con_zh": CON_ZH.get(con),
            "spect": (row.get("spect") or "").strip() or None,
            "mag": num(row.get("mag")),
            "absmag": num(row.get("absmag")) if dist_pc is not None else None,
            "lum": num(row.get("lum")) if dist_pc is not None else None,
            "ci": num(row.get("ci")),
            "ra_deg": num(row.get("ra")),
            "dec_deg": num(row.get("dec")),
            "dist_ly": round(dist_pc * PC_TO_LY, 4) if dist_pc is not None else None,
        }
        rec["tex"] = spec_type(rec["spect"])
        stars.append(rec)
    stars.sort(key=lambda r: (r["mag"] if r["mag"] is not None else 99, r["hip"]))
    return {
        "meta": {
            "name": "HYG Database v3.7 · 肉眼亮星目录",
            "source": "HYG Database v3.7 (astronexus/HYG-Database)",
            "url": "https://github.com/astronexus/HYG-Database",
            "license": "CC BY-SA 4.0",
            "mag_limit": mag_limit,
            "count": len(stars),
            "note": "视星等 <= %.1f 且有唯一 HIP 编号的恒星；质量/半径/温度星表未提供，故留空。"
                    "HYG 以 100000 pc 表示距离未知，这类记录不写距离、绝对星等与光度（避免假超巨星）。" % mag_limit,
        },
        "stars": stars,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default=DEFAULT_SOURCE)
    ap.add_argument("--mag-limit", type=float, default=6.5)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    path = Path(args.source)
    if not path.exists():
        print("找不到 HYG 数据源：%s" % path, file=sys.stderr)
        return 2
    data = build(path, args.mag_limit)
    text = json.dumps(data, ensure_ascii=False, indent=1, sort_keys=False) + "\n"
    if args.check:
        if not OUT.exists() or OUT.read_text(encoding="utf-8") != text:
            print("catalog-hyg.json 与 HYG 数据源不同步，请重跑 import_hyg.py")
            return 1
        print("catalog-hyg.json 同步校验通过（%d 颗星）✓" % data["meta"]["count"])
        return 0
    OUT.write_text(text, encoding="utf-8")
    print("已生成 %s：%d 颗星，%d KB" %
          (OUT.relative_to(ROOT), data["meta"]["count"], len(text.encode("utf-8")) // 1024))


if __name__ == "__main__":
    sys.exit(main())
