#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""apply_sbdb_authority.py — 把 JPL SBDB 权威值合入 7 个 LLM 来源的小天体。

来源：reports/astro_fetch_<ts>.md 里审核过的 8 项显著差异 + 7 项新增值。
只改有 SBDB 数据支撑的字段；同步 data_source→authority、sources 加 jpl_sbdb、
verified 设为今天。保留 LLM 原有的中文名/tagline/文章等非数值字段。

幂等：重复运行只更新相同值，不重复追加 sources。

用法：
  python scripts/apply_sbdb_authority.py
  python scripts/apply_sbdb_authority.py --check
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASTRO = ROOT / "docs" / "data" / "astro.json"
TODAY = date.today().isoformat()

# 字段 → 权威值（来自 JPL SBDB API v1.3，轨道解 2026-06/10）
# 半径 = diameter/2；质量 = GM/G（CODATA 2018）；轨道要素来自 SBDB 当前解
AUTHORITY = {
    "chiron": {
        "physical": {"radius_km": 83.0, "albedo_geometric": 0.15,
                     "escape_velocity_km_s": None, "density_g_cm3": None},
        "orbit": {},
    },
    "hygiea": {
        "physical": {"mass_kg": 1.049e20, "radius_km": 203.56, "albedo_geometric": 0.0717},
        "orbit": {"eccentricity": 0.106709},
    },
    "juno": {
        "physical": {"radius_km": 123.298, "albedo_geometric": 0.214},
        "orbit": {},
    },
    "orcus": {
        "physical": {},
        "orbit": {"eccentricity": 0.220524},
    },
    "pallas": {
        "physical": {"mass_kg": 2.042e20, "density_g_cm3": 2.89,
                     "albedo_geometric": 0.155, "rotation_period_hours": 7.81322},
        "orbit": {},
    },
    "quaoar": {
        "physical": {"rotation_period_hours": 8.84},
        "orbit": {"semimajor_axis_km": 6.456e9, "orbital_period_days": 103553,
                  "eccentricity": 0.0352002},
    },
    "sedna": {
        "physical": {},
        "orbit": {"semimajor_axis_km": 8.134e10, "orbital_period_days": 4.631e6,
                  "eccentricity": 0.859882},
    },
}

# 这些对象由 LLM 生成的密度/温度等缺权威依据，保留但标记「待核」
NOTES = {
    "chiron": "权威字段取自 JPL SBDB（2026-06 轨道解）；未被 SBDB 覆盖的字段保留原值待核。",
    "hygiea": "权威字段取自 JPL SBDB（2026-06 轨道解）；未被 SBDB 覆盖的字段保留原值待核。",
    "juno": "权威字段取自 JPL SBDB（2026-06 轨道解）；未被 SBDB 覆盖的字段保留原值待核。",
    "orcus": "权威字段取自 JPL SBDB（2026-06 轨道解）；未被 SBDB 覆盖的字段保留原值待核。",
    "pallas": "权威字段取自 JPL SBDB（2026-06 轨道解）；未被 SBDB 覆盖的字段保留原值待核。",
    "quaoar": "权威字段取自 JPL SBDB（2026-10 轨道解）；未被 SBDB 覆盖的字段保留原值待核。",
    "sedna": "权威字段取自 JPL SBDB（2026-06 轨道解）；未被 SBDB 覆盖的字段保留原值待核。",
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    data = json.loads(ASTRO.read_text(encoding="utf-8"))
    objects = data["objects"]
    by_id = {o["id"]: o for o in objects}

    changed = 0
    for oid, fields in AUTHORITY.items():
        o = by_id.get(oid)
        if not o:
            print("[warn] 库中无对象：", oid)
            continue
        for group, vals in fields.items():
            target = o.setdefault(group, {})
            for k, v in vals.items():
                if target.get(k) != v:
                    target[k] = v
                    changed += 1

        # 质量/半径变了 → 重算由它们派生的密度与逃逸速度，保持物理自洽
        ph = o.setdefault("physical", {})
        m, r = ph.get("mass_kg"), ph.get("radius_km")
        if m and r and r >= 200:
            derived_d = m / (4 / 3 * math.pi * (r * 1000) ** 3) / 1000
            if ph.get("density_g_cm3") is not None:
                if abs(ph["density_g_cm3"] - derived_d) / derived_d > 0.01:
                    ph["density_g_cm3"] = round(derived_d, 6)
                    changed += 1
            if ph.get("escape_velocity_km_s") is not None:
                derived_esc = math.sqrt(2 * 6.674e-11 * m / (r * 1000)) / 1000
                if abs(ph["escape_velocity_km_s"] - derived_esc) / derived_esc > 0.01:
                    ph["escape_velocity_km_s"] = round(derived_esc, 6)
                    changed += 1

        o["data_source"] = "authority"
        sources = o.setdefault("sources", [])
        if "jpl_sbdb" not in sources:
            sources.append("jpl_sbdb")
            changed += 1
        o["verified"] = TODAY
        if NOTES[oid] not in (o.get("note") or ""):
            o["note"] = (str(o.get("note") or "") + " " + NOTES[oid]).strip()
            changed += 1

    if args.check:
        print("[check] 权威字段已是最新" if changed == 0 else f"[check] 还有 {changed} 处待合入")
        return 0 if changed == 0 else 1

    if changed == 0:
        print("[skip] 已全部合入，无变化")
        return 0
    ASTRO.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[write] 已合入 {changed} 处权威字段 → {ASTRO.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
