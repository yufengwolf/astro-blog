#!/usr/bin/env python3
"""import_moons.py — 从 NASA NSSDC 行星卫星事实表批量补充卫星到 docs/data/astro.json。

数据源（公共领域，NASA Goddard）：
  joviansatfact / saturniansatfact / uraniansatfact / neptuniansatfact
原始 HTML 由 fetch_astro_data.py 缓存在 scripts/.cache/fetch/nssdc/，本脚本只读缓存、不联网。

默认只收录“主要卫星”（平均半径 ≥ 10 km），跳过：
  - 已收录对象（按 id / name_en 判重）
  - 仅有临时编号的卫星（S/20xx Xn，未正式命名，无法给出中文名）
  - 平均半径 < 阈值的微小卫星

字段映射：
  Bulk 表    Mass(10^20 kg) → mass_kg（×1e20）; Radius(km，三轴取几何平均) → radius_km;
             Mean density(kg/m^3) → density_g_cm3（÷1000）; Visual geometric albedo → albedo
  Orbital 表 Semi-major axis(10^3 km) → semimajor_axis_km（×1000）; OrbitalPeriod(days,
             逆行为期带 R 后缀) → orbital_period_days; Inclination → inclination_deg;
             Eccentricity → eccentricity; RotationPeriod=S → 同步自转（= 轨道周期×24h）
  重力/逃逸速度/密度派生量由 add_object.compose 统一计算。

用法：
  python scripts/import_moons.py --dry-run          # 预览将新增的对象（不写盘）
  python scripts/import_moons.py                    # 写入 astro.json（不自动出图/建站）
  python scripts/import_moons.py --min-radius 5     # 放宽半径门槛
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import fetch_astro_data as F   # noqa: E402  复用 HTML 表格解析
import add_object as A         # noqa: E402  复用 compose / slugify

ASTRO = ROOT / "docs" / "data" / "astro.json"
CACHE = ROOT / "scripts" / ".cache" / "fetch" / "nssdc"
DATE = "2026-12-07"

# page → (parent id, 中文前缀, 母行星中文, 英文, source id, 源页更新日期)
PAGES = {
    "joviansatfact": ("jupiter", "木卫", "木星", "Jupiter", "nssdc_joviansatfact", "2023-12-06"),
    "saturniansatfact": ("saturn", "土卫", "土星", "Saturn", "nssdc_saturniansatfact", "2025-07-22"),
    "uraniansatfact": ("uranus", "天卫", "天王星", "Uranus", "nssdc_uraniansatfact", "2023-03-11"),
    "neptuniansatfact": ("neptune", "海卫", "海王星", "Neptune", "nssdc_neptuniansatfact", "2024-03-11"),
}

# 罗马数字 → 阿拉伯数字（供“木卫XIV → 木卫十四”中文名推导）
_ROMAN_VAL = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
# NSSDC 个别行未带罗马编号，按 IAU 正式编号手工补
MANUAL_ROMAN = {"Mab": 26, "Hippocamp": 14}
_CN_DIGIT = "零一二三四五六七八九"


def roman_to_int(s: str) -> int | None:
    if not s:
        return None
    total = prev = 0
    for ch in reversed(s):
        v = _ROMAN_VAL.get(ch, 0)
        if not v:
            return None
        total += -v if v < prev else v
        prev = max(prev, v)
    return total or None


def parse_roman(raw: str) -> int | None:
    """从 'Thebe (XIV)' / 'Mimas (SI)' / 'Miranda (UV)' 中取罗马数字。
    [SUN]? 前缀只吸收 S/U/N，避免贪婪吃掉罗马数字首字母（如 XXV→XV）。"""
    m = re.search(r"\(([SUN]?)([IVXLCDM]+)(?:[,\)])", raw)
    return roman_to_int(m.group(2)) if m else None


def cn_number(n: int) -> str:
    if n < 10:
        return _CN_DIGIT[n]
    if n == 10:
        return "十"
    if n < 20:
        return "十" + _CN_DIGIT[n % 10]
    if n < 100:
        tens, ones = divmod(n, 10)
        return _CN_DIGIT[tens] + "十" + (_CN_DIGIT[ones] if ones else "")
    return str(n)


def clean_name(raw: str) -> str:
    return re.sub(r"\s*\(.*\)$", "", raw).strip()


def num(s: str) -> float | None:
    """NSSDC 数值：去千分位、去逆行 R 后缀、识别 n/a。"""
    s = (s or "").strip().replace(",", "")
    for suffix in ("R", "r"):
        if s.endswith(suffix):
            s = s[:-1].strip()
    if not s or s.lower() in {"n/a", "na", "-", "—"}:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def mean_radius(s: str) -> float | None:
    """'210 x 185 x 183' 三轴尺寸取几何平均；“122” 单值直接返回。"""
    vals = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", s or "")]
    if not vals:
        return None
    if len(vals) == 1:
        return vals[0]
    if len(vals) == 3:
        return (vals[0] * vals[1] * vals[2]) ** (1 / 3)
    return sum(vals) / len(vals)


def load_page(page: str) -> tuple[list[list[str]], dict[str, list[str]]]:
    """返回 (bulk 数据行, 清理名→orbital 数据行)。"""
    path = CACHE / f"{page}.html"
    if not path.exists():
        raise SystemExit(f"缺少缓存 {path}，请先运行：python scripts/fetch_astro_data.py status")
    html = F.normalize_captions(path.read_text(encoding="utf-8", errors="replace"))
    secs = dict(F.split_sections(html))
    bulk = F.parse_tables(secs["Bulk parameters"])[0]
    orb = F.parse_tables(secs["Orbital parameters"])[0]
    orb_map = {}
    for r in orb:
        if len(r) >= 7 and r[0].strip():
            key = clean_name(r[0])
            if key and not re.match(r"^(Semi|Orbital|Period|Rotation|Inclination|Eccentricity)", key):
                orb_map[key] = r
    return bulk, orb_map


def build(page: str, min_radius: float, existing_ids: set[str], existing_names: set[str]):
    parent, prefix, pzh, pen, sid, sdate = PAGES[page]
    bulk, orb_map = load_page(page)
    out, skipped = [], []
    for r in bulk:
        if len(r) < 5:
            continue  # 表头/分组行（如“Galilean Satellites”）
        raw = r[0].strip()
        name_en = clean_name(raw)
        if not name_en or name_en.lower() in {"satellite", "satellites"}:
            continue
        if re.match(r"^S/\d{4}", name_en):      # 仅临时编号，未命名
            skipped.append((name_en, "临时编号"))
            continue
        rmean = mean_radius(r[2])
        if rmean is None or rmean < min_radius:
            continue
        # 判重
        oid = A.slugify(name_en)
        if oid in existing_ids or name_en.lower() in existing_names:
            continue
        roman = parse_roman(raw) or MANUAL_ROMAN.get(name_en)
        if not roman:
            skipped.append((name_en, "无罗马编号"))
            continue

        mass = num(r[1])
        dens = num(r[3])
        albedo = num(r[4])
        orow = orb_map.get(name_en) or []
        a = num(orow[1]) * 1000.0 if len(orow) > 1 and num(orow[1]) is not None else None
        period = num(orow[3]) if len(orow) > 3 else None
        incl = num(orow[5]) if len(orow) > 5 else None
        ecc = num(orow[6]) if len(orow) > 6 else None
        rot = (orow[4] if len(orow) > 4 else "").strip().upper()
        v = (2 * math.pi * a / (period * 86400.0)) if (a and period) else None

        diameter = round(rmean * 2)
        irregular = (a is not None and a > 1e6) or (incl is not None and incl > 20)
        tagline = f"{pzh}的{'不规则' if irregular else '内侧'}卫星，平均直径约 {diameter} 公里"
        tagline_en = (f"{'Irregular' if irregular else 'Inner'} moon of {pen}, "
                      f"mean diameter ~{diameter} km")

        obj_in = {
            "id": oid,
            "name": prefix + cn_number(roman),
            "name_en": name_en,
            "category": "moon",
            "parent": parent,
            "tagline": tagline,
            "physical": {
                # 质量取 3 位有效数字，避免 6.999999e15 之类的浮点噪声
                "mass_kg": float(f"{mass * 1e20:.3g}") if mass is not None else None,
                "radius_km": round(rmean, 1),
                "density_g_cm3": round(dens / 1000.0, 4) if dens is not None else None,
                "albedo": albedo,
            },
            "orbit": {
                "semimajor_axis_km": round(a, 3) if a is not None else None,
                "orbital_period_days": period,
                "orbital_velocity_km_s": round(v, 4) if v is not None else None,
                "inclination_deg": incl,
                "eccentricity": ecc,
                "rotation_period_hours": (period * 24.0) if (rot == "S" and period) else None,
            },
        }
        o = A.compose(obj_in, data_source="authority")
        o["tagline_en"] = tagline_en
        o["sources"] = [sid]
        o["source_dates"] = {sid: sdate}
        o["verified"] = DATE
        o["data_verified"] = True
        o["rings"] = False
        o["moons"] = {"count": 0, "notable": []}
        o["physical"]["albedo_geometric"] = albedo
        if mass is None:
            o["note"] = "质量/密度未测定（NASA NSSDC 未给出），仅半径与轨道参数。"
        else:
            o["note"] = ""
        out.append(o)
    return out, skipped


def main():
    ap = argparse.ArgumentParser(description="从 NSSDC 卫星表导入主要卫星到 astro.json")
    ap.add_argument("--min-radius", type=float, default=10.0, help="平均半径门槛（km，默认 10）")
    ap.add_argument("--dry-run", action="store_true", help="只打印，不写盘")
    args = ap.parse_args()

    data = json.loads(ASTRO.read_text(encoding="utf-8"))
    objs = data["objects"]
    existing_ids = {o["id"] for o in objs}
    existing_names = {str(o.get("name_en", "")).strip().lower() for o in objs}

    all_new, all_skip = [], []
    for page in PAGES:
        new, skip = build(page, args.min_radius, existing_ids, existing_names)
        # 同批内再判重（防止跨页同名）
        existing_ids |= {o["id"] for o in new}
        existing_names |= {o["name_en"].lower() for o in new}
        all_new.extend(new)
        all_skip.extend(skip)
        print(f"[{page}] 新增 {len(new)}: " + ", ".join(f"{o['name']}({o['name_en']})" for o in new))

    if all_skip:
        print("跳过：" + ", ".join(f"{n}（{why}）" for n, why in all_skip))
    print(f"\n合计新增 {len(all_new)} 颗卫星")

    if args.dry_run:
        print("\n=== DRY-RUN 预览 ===")
        for o in all_new:
            ph, orb = o["physical"], o["orbit"]
            print(f"  {o['name']:8s} {o['name_en']:12s} R={ph['radius_km']:.1f}km "
                  f"M={ph['mass_kg']} a={orb['semimajor_axis_km']} P={orb['orbital_period_days']}")
        return 0

    if not all_new:
        print("无新增，未写盘。")
        return 0
    objs.extend(all_new)
    data["meta"]["object_count"] = len(objs)
    data["meta"]["updated"] = DATE
    ASTRO.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"已写入 {ASTRO}，当前共 {len(objs)} 个天体")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
