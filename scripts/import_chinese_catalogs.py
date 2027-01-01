#!/usr/bin/env python3
"""import_chinese_catalogs.py — 把中国传统星表导入 docs/data/（二十八宿 / 石氏星经 / 星官 / 古天文参考星表）。

数据源：astro-catalog-db 的 v4 抓取产物（NADC 国家天文科学数据中心 + Stellarium chinese）：
  - data/derived/xiu28.json                    二十八宿距星对照表（28 行）
  - data/derived/shi_star_catalog.json         石氏星经主表（120 行）
  - data/derived/stellarium_chinese_asterisms.json  318 星官（中英文名 + HIP 连线）
  - data/raw/v4/nadc_caafrc.csv                中国古天文基础参考星表（15,537 星）

产物（docs/data/，均带 meta 溯源说明；自动复制到 site/data/ 可直接下载）：
  xiu28.json                       二十八宿距星 + 站内恒星 id（hip_<HIP>）与显示名
  shi_star_catalog.json            石氏星经 120 行 + 站内恒星 id
  stellarium_chinese_asterisms.json  318 星官
  nadc_caafrc.json                 古天文基础参考星表 15,537 星（原始列名原样保留）

对应关系只按 HIP 精确匹配站内 HYG 恒星（id = hip_<HIP>，见 import_hyg.py），不做名称模糊匹配。
用法：python scripts/import_chinese_catalogs.py [--src DIR] [--check]
"""
import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "docs" / "data"
DEFAULT_SRC = Path(r"C:/Users/99432/code/astro-catalog-db")

OUT_XIU = "xiu28.json"
OUT_SHI = "shi_star_catalog.json"
OUT_AST = "stellarium_chinese_asterisms.json"
OUT_CAAF = "nadc_caafrc.json"

CAAF_META = {
    "name": "中国古天文基础参考星表",
    "name_en": "Chinese Ancient Astronomical Fundamental Reference Star Catalog",
    "source": "NADC 国家天文科学数据中心（中国科学院国家天文台）",
    "author": "Boliang He 等",
    "doi": "10.12149/100877",
    "url": "https://nadc.china-vo.org/res/r100877",
    "license": "CC BY 4.0",
    "epoch": "J2000.0",
    "selection": "Vmag < 7",
    "fields": {
        "HIP": "HIP 编号",
        "RA": "ICRS 赤经（度，J2000.0）",
        "Dec": "ICRS 赤纬（度，J2000.0）",
        "Vmag": "V 波段视星等（mag）",
        "pmRA": "赤经方向自行 RA*cos(Dec)（mas/yr）",
        "pmDE": "赤纬方向自行（mas/yr）",
        "Plx": "三角视差（mas）",
        "RV": "视向速度（km/s）",
    },
    "note": "基于 Hipparcos 并融合 HIP2 / XHIP 参数，统一归算到 J2000.0；"
            "可用自行回推古代历元位置（如 astropy SkyCoord.apply_space_motion），"
            "用于古代星表证认与复现。",
}


def _read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _num(s):
    s = (s or "").strip()
    if not s:
        return None
    try:
        v = float(s)
    except ValueError:
        return None
    return int(v) if v.is_integer() and "." not in s else v


def load_hyg():
    """站内 HYG 全表（优先估算版），返回 hip → 恒星记录。"""
    for name in ("catalog-hyg-estimated.json", "catalog-hyg.json"):
        p = DATA_DIR / name
        if p.exists():
            rows = _read_json(p).get("stars", [])
            return {int(s["hip"]): s for s in rows if s.get("hip") is not None}
    raise FileNotFoundError("找不到 docs/data/catalog-hyg-estimated.json，请先运行 import_hyg.py")


def load_zh_names():
    proper = _read_json(DATA_DIR / "proper_zh.json") if (DATA_DIR / "proper_zh.json").exists() else {}
    asterism = _read_json(DATA_DIR / "asterism_zh.json") if (DATA_DIR / "asterism_zh.json").exists() else {}
    return proper.get("hip", {}), proper.get("proper", {}), asterism.get("stars", {})


def _display_name(star, hip_zh, proper_zh, asterism_zh, fallback_bayer=None):
    """与 gen_pages.bright_names 同口径的站内显示名（HIP 精确命中优先）。"""
    hip = str(star["hip"])
    bayer = star.get("bayer") or fallback_bayer or ""
    name = (hip_zh.get(hip) or proper_zh.get((star.get("proper") or "").lower())
            or (asterism_zh.get(hip) or {}).get("name"))
    if name:
        return name
    con_zh = star.get("con_zh") or star.get("con") or ""
    if bayer:
        return f"{con_zh}座 {bayer}"
    return f"HIP {hip}"


def build_xiu28(src, hyg, zh):
    hip_zh, proper_zh, asterism_zh = zh
    data = _read_json(src / "data" / "derived" / "xiu28.json")
    rows = []
    for row in data["xiu"]:
        row = json.loads(json.dumps(row, ensure_ascii=False))  # deep copy
        det = row["determinative"]
        hip = int(det["hip"])
        star = hyg.get(hip)
        det["star_id"] = f"hip_{hip}" if star else None
        det["star_name"] = _display_name(star, hip_zh, proper_zh, asterism_zh,
                                         det.get("bayer")) if star else None
        if row["xiu"] == "觜":
            row["notes"] = list(row.get("notes") or []) + [
                "口径说明：本站采用通行中文星名（λ Ori HIP 26207 = 觜宿一、φ1 Ori HIP 26176 = 觜宿二）；"
                "NADC 石氏星经以西南星 φ1 Ori 为觜宿距星，两套管用名不一致，距星仍按石氏星经原文保留。"
            ]
        rows.append(row)
    meta = dict(data["meta"])
    meta.update({
        "count": len(rows),
        "imported_by": "scripts/import_chinese_catalogs.py",
        "linkage": "determinative.star_id 为站内恒星 id（hip_<HIP>），可在总览/搜索/对比页按 `?object=<id>` 打开；"
                   "star_name 为站内显示名（中文星官名优先）。仅按 HIP 精确匹配。",
    })
    return {"meta": meta, "xiu": rows}


def build_shi(src, hyg, zh):
    hip_zh, proper_zh, asterism_zh = zh
    data = _read_json(src / "data" / "derived" / "shi_star_catalog.json")
    rows = []
    for row in data["stars"]:
        row = dict(row)
        hip = row.get("hip")
        star = hyg.get(int(hip)) if hip is not None else None
        row["star_id"] = f"hip_{int(hip)}" if star else None
        row["star_name"] = _display_name(star, hip_zh, proper_zh, asterism_zh) if star else None
        rows.append(row)
    meta = dict(data["meta"])
    meta.update({
        "count": len(rows),
        "imported_by": "scripts/import_chinese_catalogs.py",
        "linkage": "hip / star_id 对应站内 HYG 恒星（hip_<HIP>）；无匹配时 star_id 为 null。",
    })
    return {"meta": meta, "stars": rows}


def build_asterisms(src):
    data = _read_json(src / "data" / "derived" / "stellarium_chinese_asterisms.json")
    meta = dict(data["meta"])
    meta["imported_by"] = "scripts/import_chinese_catalogs.py"
    meta["count"] = len(data["asterisms"])
    return {"meta": meta, "asterisms": data["asterisms"]}


def build_caafrc(src):
    path = src / "data" / "raw" / "v4" / "nadc_caafrc.csv"
    stars = []
    with path.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            rec = {}
            for k in ("HIP", "RA", "Dec", "Vmag", "pmRA", "pmDE", "Plx", "RV"):
                v = _num(row.get(k))
                rec[k] = v
            if rec["HIP"] is not None:
                rec["HIP"] = int(rec["HIP"])
            stars.append(rec)
    stars.sort(key=lambda r: r["HIP"] if r["HIP"] is not None else 10**9)
    meta = dict(CAAF_META)
    meta["count"] = len(stars)
    meta["imported_by"] = "scripts/import_chinese_catalogs.py"
    return {"meta": meta, "stars": stars}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=str(DEFAULT_SRC), help="astro-catalog-db 仓库目录")
    ap.add_argument("--check", action="store_true", help="只校验 docs/data 与源数据同步，不写盘")
    args = ap.parse_args()
    src = Path(args.src)
    if not (src / "data" / "derived" / "xiu28.json").exists():
        print(f"找不到 v4 派生数据：{src}/data/derived/xiu28.json（先跑 astro-catalog-db/collect/fetch_v4.py 与 derive_v4.py）",
              file=sys.stderr)
        return 2

    hyg = load_hyg()
    zh = load_zh_names()
    payloads = {
        OUT_XIU: build_xiu28(src, hyg, zh),
        OUT_SHI: build_shi(src, hyg, zh),
        OUT_AST: build_asterisms(src),
        OUT_CAAF: build_caafrc(src),
    }
    texts = {name: json.dumps(obj, ensure_ascii=False, indent=1) + "\n"
             for name, obj in payloads.items()}

    if args.check:
        stale = [name for name, text in texts.items()
                 if not (DATA_DIR / name).exists()
                 or (DATA_DIR / name).read_text(encoding="utf-8") != text]
        if stale:
            print("以下 docs/data 产物与 v4 数据源不同步，请重跑 import_chinese_catalogs.py：")
            for s in stale:
                print("  - " + s)
            return 1
        print("中国传统星表同步校验通过：" + "、".join(
            f"{n}({len(p.get('xiu') or p.get('stars') or p.get('asterisms') or [])})" for n, p in payloads.items()) + " ✓")
        return 0

    for name, text in texts.items():
        (DATA_DIR / name).write_text(text, encoding="utf-8")
        print(f"已生成 docs/data/{name}：{len(text.encode('utf-8')) // 1024} KB")
    linked = sum(1 for r in payloads[OUT_XIU]["xiu"] if r["determinative"]["star_id"])
    print(f"二十八宿距星站内匹配：{linked}/28；"
          f"石氏星经站内匹配：{sum(1 for r in payloads[OUT_SHI]['stars'] if r['star_id'])}/{len(payloads[OUT_SHI]['stars'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
