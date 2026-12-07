#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""estimate_stellar.py — 为 HYG 有名字亮星推算温度/半径/质量，并把「依据」写进数据。

用户 2026-12-07 拍板：天体物理量允许估算，但必须标注是估算 + 给出依据。
本脚本只做「有物理公式/经验关系兜底」的推算，不臆造数值：

  温度 T_eff  ← B−V 色指数，Ballesteros(2012) 经验公式
  半径 R/R☉   ← 斯特藩-玻尔兹曼定律 L = 4πR²σT⁴，用 HYG 的 lum 和上一步 T
  质量 M/M☉   ← 光谱型主序典型质量表（Mamajek 序列）；明确标注「主序假设」

每个推算值都带 method 说明与 confidence 等级：
  medium — 物理定律直接换算（半径）、经验公式（温度）
  low    — 依赖主序假设（质量），巨星/白矮星会显著偏离

输入：docs/data/catalog-hyg.json（8870 条 HYG v3.7）
输出：docs/data/catalog-bright.json（1539 条有专名或拜耳编号的亮星）
幂等：输出无变化则跳过写出。

用法:
  python scripts/estimate_stellar.py
  python scripts/estimate_stellar.py --check      # 只校验输出是否最新
  python scripts/estimate_stellar.py --limit 20   # 试点：只处理前 20 颗
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "docs" / "data" / "catalog-hyg.json"
OUT = ROOT / "docs" / "data" / "catalog-bright.json"

T_SUN = 5772.0  # K，太阳有效温度（IAU 2015 推荐值）

# 光谱型 → 主序典型质量（M☉），Mamajek 现代矮星序列的近似代表值。
# 只用于「主序假设」下的粗估，巨星/白矮星会显著偏离 —— 必须随值标注。
MASS_BY_SPECTRAL = {
    "O5": 40.0, "O6": 32.0, "O7": 25.0, "O8": 20.0, "O9": 16.0,
    "B0": 17.5, "B1": 12.0, "B2": 9.0,  "B3": 7.0,  "B4": 6.0,
    "B5": 5.9,  "B6": 5.0,  "B7": 4.4,  "B8": 3.8,  "B9": 3.2,
    "A0": 2.9,  "A1": 2.7,  "A2": 2.5,  "A3": 2.3,  "A4": 2.2,
    "A5": 2.0,  "A6": 1.9,  "A7": 1.8,  "A8": 1.7,  "A9": 1.6,
    "F0": 1.6,  "F1": 1.5,  "F2": 1.45, "F3": 1.4,  "F4": 1.35,
    "F5": 1.3,  "F6": 1.25, "F7": 1.2,  "F8": 1.15, "F9": 1.1,
    "G0": 1.05, "G1": 1.02, "G2": 1.0,  "G3": 0.98, "G4": 0.96,
    "G5": 0.94, "G6": 0.92, "G7": 0.90, "G8": 0.88, "G9": 0.85,
    "K0": 0.80, "K1": 0.77, "K2": 0.74, "K3": 0.70, "K4": 0.66,
    "K5": 0.62, "K6": 0.58, "K7": 0.55, "K8": 0.52, "K9": 0.50,
    "M0": 0.47, "M1": 0.43, "M2": 0.40, "M3": 0.35, "M4": 0.30,
    "M5": 0.24, "M6": 0.19, "M7": 0.15, "M8": 0.12, "M9": 0.10,
}

METHOD_TEMP = "由 B−V 色指数经 Ballesteros(2012) 经验公式换算，误差约 ±3%"
METHOD_RADIUS = "由光度 L 与有效温度 T 经斯特藩-玻尔兹曼定律 L=4πR²σT⁴ 反推"
METHOD_MASS = "按光谱型查主序典型质量表（Mamajek 序列）；巨星/白矮星会明显偏离"


def ballesteros_temp(bv: float) -> float:
    """B−V 色指数 → 有效温度（K），Ballesteros' Formula。"""
    x = 0.92 * bv
    return 4600.0 * (1.0 / (x + 1.7) + 1.0 / (x + 0.62))


def spectral_key(spect: str | None) -> str | None:
    """从光谱型字符串提取 O5..M9 的键；带光度级/特殊前缀的返回 None 或不精确键。"""
    if not spect:
        return None
    m = re.match(r"^([OBAFGKM])([0-9])", spect.strip().upper())
    if not m:
        return None
    return m.group(1) + m.group(2)


def estimate(star: dict) -> dict:
    """返回 estimate 子对象：value + unit + method + confidence。"""
    out: dict = {}
    bv = star.get("ci")
    lum = star.get("lum")

    # 温度：B−V 经验公式（色指数受星际红化影响，但近距亮星影响很小）
    if bv is not None and -0.5 <= bv <= 2.5:
        t = ballesteros_temp(bv)
        if 2000 <= t <= 50000:
            out["temp_k"] = {
                "value": round(t),
                "unit": "K",
                "method": METHOD_TEMP,
                "confidence": "medium",
            }

    # 半径：L/L☉ = (R/R☉)² (T/T☉)⁴  →  R/R☉ = sqrt(L) · (T☉/T)²
    t = out.get("temp_k", {}).get("value")
    if lum is not None and lum > 0 and t:
        r = math.sqrt(lum) * (T_SUN / t) ** 2
        if 0.001 < r < 5000:
            out["radius_sun"] = {
                "value": round(r, 2),
                "unit": "R☉",
                "method": METHOD_RADIUS,
                "confidence": "medium",
            }

    # 质量：光谱型主序典型值 —— 只做「主序假设」粗估。
    # 若 B−V 换算的温度对应的主序光度远小于实测光度（>5 倍），说明是巨星/超巨星，
    # 主序质量完全不可用，此时不出质量值（避免老人星 1.6 M☉ 这类严重误导）。
    sk = spectral_key(star.get("spect"))
    if sk and sk in MASS_BY_SPECTRAL:
        is_giant = False
        if lum is not None and t:
            # 由质量反推主序光度 L ∝ M^3.5（近似）
            m_main = MASS_BY_SPECTRAL[sk]
            l_main = m_main ** 3.5
            if lum > l_main * 5:
                is_giant = True
        if not is_giant:
            out["mass_sun"] = {
                "value": MASS_BY_SPECTRAL[sk],
                "unit": "M☉",
                "method": METHOD_MASS,
                "confidence": "low",
            }
        else:
            out["mass_unavailable"] = {
                "reason": "该星光度远超同光谱型主序星，属巨星/超巨星；主序质量关系不适用，故不出质量值",
                "confidence": "low",
            }
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="只校验输出是否最新")
    ap.add_argument("--limit", type=int, help="试点：只处理前 N 颗")
    args = ap.parse_args()

    src = json.loads(SRC.read_text(encoding="utf-8"))
    stars = [s for s in src["stars"] if s.get("proper") or s.get("bayer")]
    if args.limit:
        stars = stars[: args.limit]

    result = []
    for s in stars:
        item = dict(s)
        est = estimate(s)
        if est:
            item["estimate"] = est
        result.append(item)

    payload = {
        "meta": {
            "name": "HYG v3.7 · 有名字亮星（含估算物理量）",
            "source": src["meta"].get("source"),
            "url": src["meta"].get("url"),
            "license": src["meta"].get("license"),
            "count": len(result),
            "mag_limit": src["meta"].get("mag_limit", 6.5),
            "parent_catalog": "catalog-hyg.json",
            "selection": "有专名(proper)或拜耳编号(bayer)的恒星",
            "estimate_note": "温度/半径/质量为推算值，均带 method 与 confidence；质量基于主序假设，巨星/白矮星会明显偏离。",
            "t_sun_k": T_SUN,
        },
        "stars": result,
    }

    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    if args.check:
        if not OUT.exists():
            print("[check] 输出不存在：", OUT)
            return 1
        if OUT.read_text(encoding="utf-8") != text:
            print("[check] 输出已过期，请重跑 estimate_stellar.py")
            return 1
        print("[check] 输出最新：%d 颗" % len(result))
        return 0

    if OUT.exists() and OUT.read_text(encoding="utf-8") == text:
        print("[skip] 输出无变化：%d 颗" % len(result))
        return 0
    OUT.write_text(text, encoding="utf-8")
    print("[write] %s：%d 颗" % (OUT.relative_to(ROOT), len(result)))
    n = sum(1 for s in result if "estimate" in s)
    print("[done] %d/%d 颗带估算值" % (n, len(result)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
