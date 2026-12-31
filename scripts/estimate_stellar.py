#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""estimate_stellar.py — 为 HYG 全表 8870 星推算温度/半径/质量，并把「依据」写进数据。

用户 2026-12-07 拍板：天体物理量允许估算，但必须标注是估算 + 给出依据；
2026-12-31 扩展为全表统一估算（原先只有 1539 颗有名字亮星带估算）。
本脚本只做「有物理公式/经验关系兜底」的推算，不臆造数值：

  温度 T_eff  ← B−V 色指数，Ballesteros(2012) 经验公式
  热光度 L_bol ← V 波段绝对星等 + Flower(1996) 热改正 BC_V（HYG 的 lum 只是 V 波段，不能直接用）
  半径 R/R☉   ← 斯特藩-玻尔兹曼定律 L_bol = 4πR²σT⁴，用上一步 L_bol 和 T
  质量 M/M☉   ← 光谱型主序典型质量表（Mamajek 序列）；I/II/III 型直接判为巨星，不出质量

每个推算值都带 method 说明与 confidence 等级：
  medium — 物理定律直接换算（半径）、经验公式（温度）
  low    — 依赖主序假设（质量），巨星/白矮星会显著偏离

输入：docs/data/catalog-hyg.json（8870 条 HYG v3.7 星表原样导入，由 import_hyg.py 校验）
输出：
  docs/data/catalog-hyg-estimated.json（8870 条全量，含 estimate）
  docs/data/catalog-bright.json（1539 条有专名或拜耳编号的亮星，全量估算的子集）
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
HYG_EST = ROOT / "docs" / "data" / "catalog-hyg-estimated.json"
OUT = ROOT / "docs" / "data" / "catalog-bright.json"

T_SUN = 5772.0  # K，太阳有效温度（IAU 2015 推荐值）
R_SUN_KM = 695700.0   # 太阳半径（km），与 gen_pages.py 同口径
M_SUN_KG = 1.9884e30  # 太阳质量（kg），与 gen_pages.py 同口径

# 热改正（bolometric correction）换算常数：Flower(1996) 零点 + Torres(2010) 校正系数
M_V_SUN = 4.812      # 太阳 V 波段绝对星等
BC_V_SUN = -0.080    # Flower 表的太阳热改正零点
M_BOL_SUN = M_V_SUN + BC_V_SUN  # 4.732，用于 L_bol/L☉ = 10^(-0.4(M_V + BC_V - M_bol,☉))
# 物理护栏：本地亮星中 V 波段绝对星等不会亮于约 −10 等；已知最大恒星半径约 2150 R☉。
# 超出视为距离/视差/色指数不可靠，宁可不出值，也不产出假超巨星。
ABS_MAG_MIN = -10.0
R_MAX_SUN = 3000.0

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
METHOD_LUM = "由 V 波段绝对星等经 Flower(1996) 热改正（BC_V）换算为热光度；距离与 BC 是主要误差源"
METHOD_RADIUS = ("由热光度 L_bol 与有效温度 T 经斯特藩-玻尔兹曼定律 L=4πR²σT⁴ 反推；"
                 "L_bol = V 波段绝对星等 + Flower(1996) 热改正")
METHOD_MASS = "按光谱型查主序典型质量表（Mamajek 序列）；巨星/白矮星会明显偏离"


def ballesteros_temp(bv: float) -> float:
    """B−V 色指数 → 有效温度（K），Ballesteros' Formula。"""
    x = 0.92 * bv
    return 4600.0 * (1.0 / (x + 1.7) + 1.0 / (x + 0.62))


def bolometric_correction(t_eff: float) -> float:
    """Flower(1996) BC_V 多项式（Torres 2010 校正系数），适用 3500–50000 K。

    低于 3500 K 取 3500 K 端点值：Flower 表在更冷的巨星端本就不稳定，
    继续外推会把红超巨星的半径夸大数倍。高于 50000 K 同理夹紧。
    """
    t = min(max(t_eff, 3500.0), 50000.0)
    x = math.log10(t)
    if x < 3.70:
        return (-0.190537291496456e5 + 0.155144866764412e5 * x
                - 0.421278819301717e4 * x ** 2 + 0.381476328422343e3 * x ** 3)
    if x < 3.90:
        return (-0.370510203809015e5 + 0.385672629965804e5 * x
                - 0.150651486316025e5 * x ** 2 + 0.261724637119416e4 * x ** 3
                - 0.170623810323864e3 * x ** 4)
    return (-0.118115450538963e6 + 0.137145973583929e6 * x
            - 0.636233812100225e5 * x ** 2 + 0.147412923562646e5 * x ** 3
            - 0.170587278406872e4 * x ** 4 + 0.788731721804990e2 * x ** 5)


def spectral_key(spect: str | None) -> str | None:
    """从光谱型字符串提取 O5..M9 的键；带光度级/特殊前缀的返回 None 或不精确键。"""
    if not spect:
        return None
    m = re.match(r"^([OBAFGKM])([0-9])", spect.strip().upper())
    if not m:
        return None
    return m.group(1) + m.group(2)


def luminosity_class(spect: str | None) -> str | None:
    """从光谱型里取光度级（I/II/III/IV/V），取不到返回 None。

    只用于判断「是不是巨星/超巨星」：主序质量表对这类星完全不适用，
    尤其距离未知、没有光度可交叉验证时，绝不能再套主序质量。
    """
    if not spect:
        return None
    sp = spect.strip().upper()
    m = re.match(r"^[OBAFGKM]\d*(?:\.\d+)?", sp)
    rest = sp[m.end():] if m else sp
    m2 = re.search(r"(IV|III|II|IAB|IA|IB|I\+|I|V)", rest)
    return m2.group(1) if m2 else None


def estimate(star: dict) -> dict:
    """返回 estimate 子对象：value + unit + method + confidence。"""
    out: dict = {}
    bv = star.get("ci")
    lum_v = star.get("lum")     # HYG 的 lum 是 V 波段光度，不能直接当热光度
    mv = star.get("absmag")     # V 波段绝对星等；距离未知时 import_hyg 已置空

    # 温度：B−V 经验公式（色指数受星际红化影响，但近距亮星影响很小）
    if bv is not None and -0.5 <= bv <= 2.5:
        t = ballesteros_temp(bv)
        if 2000 <= t <= 50000:
            out["temp_k"] = {
                "value": round(t),
                "unit": "K",
                "temp_c": round(t - 273.15, 1),
                "method": METHOD_TEMP,
                "confidence": "medium",
            }

    # 热光度：HYG 的 lum 只是 V 波段；必须加 Flower(1996) 热改正才接近 L_bol。
    # L_bol/L☉ = 10^(-0.4 (M_V + BC_V - M_bol,☉))，M_bol,☉ = 4.732（Torres 2010 零点）
    t = out.get("temp_k", {}).get("value")
    lum_bol = None
    if mv is not None and mv > ABS_MAG_MIN and t:
        bc = bolometric_correction(t)
        lum_bol = 10.0 ** (-0.4 * (mv + bc - M_BOL_SUN))
        out["lum_bol_sun"] = {
            "value": round(lum_bol, 2) if lum_bol < 1e4 else round(lum_bol),
            "unit": "L☉",
            "method": METHOD_LUM,
            "confidence": "medium",
        }

    # 半径：L/L☉ = (R/R☉)² (T/T☉)⁴  →  R/R☉ = sqrt(L_bol) · (T☉/T)²
    if lum_bol is not None and t:
        r = math.sqrt(lum_bol) * (T_SUN / t) ** 2
        if 0.01 < r < R_MAX_SUN:
            out["radius_sun"] = {
                "value": round(r, 2),
                "unit": "R☉",
                # 统一单位字段：与 astro.json 的 radius_km（半径）同口径，
                # 供总览排序 / 对比页跨数据源直接比较，避免 R☉ 与 km 混排。
                "radius_km": round(r * R_SUN_KM),
                "diameter_km": round(2 * r * R_SUN_KM),
                "method": METHOD_RADIUS,
                "confidence": "medium",
            }

    # 质量：光谱型主序典型值 —— 只做「主序假设」粗估。
    # 若主序光度远小于估算热光度（>5 倍），说明是巨星/超巨星，
    # 主序质量完全不可用，此时不出质量值（避免老人星 1.6 M☉ 这类严重误导）。
    sk = spectral_key(star.get("spect"))
    lc = luminosity_class(star.get("spect"))
    # Ia/Ib/II/III 直接说明已演化，主序质量表不可用；
    # 光度级不明时才退回「实测光度远超主序」判据。
    evolved_by_class = lc in ("I", "I+", "IA", "IAB", "IB", "II", "III")
    if sk and sk in MASS_BY_SPECTRAL:
        is_giant = evolved_by_class
        l_ref = lum_bol if lum_bol is not None else lum_v
        if not is_giant and l_ref is not None and t:
            # 由质量反推主序光度 L ∝ M^3.5（近似）
            m_main = MASS_BY_SPECTRAL[sk]
            l_main = m_main ** 3.5
            if l_ref > l_main * 5:
                is_giant = True
        if not is_giant:
            out["mass_sun"] = {
                "value": MASS_BY_SPECTRAL[sk],
                "unit": "M☉",
                # 统一单位字段：与 astro.json 的 mass_kg 同口径。
                "mass_kg": MASS_BY_SPECTRAL[sk] * M_SUN_KG,
                "method": METHOD_MASS,
                "confidence": "low",
            }
        else:
            reason = ("光谱型光度级为 %s（巨星/超巨星），主序质量关系不适用，故不出质量值"
                      % lc) if evolved_by_class else \
                     "该星光度远超同光谱型主序星，属巨星/超巨星；主序质量关系不适用，故不出质量值"
            out["mass_unavailable"] = {
                "reason": reason,
                "confidence": "low",
            }
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="只校验输出是否最新")
    ap.add_argument("--limit", type=int, help="试点：只处理前 N 颗")
    args = ap.parse_args()

    src = json.loads(SRC.read_text(encoding="utf-8"))
    stars = src["stars"]
    if args.limit:
        stars = stars[: args.limit]

    # 全表统一推算：一条公式链产出，亮星表只是其中有名字/拜耳编号的子集，
    # 保证两层数据源的估算口径完全一致。
    estimated = []
    for s in stars:
        item = dict(s)
        est = estimate(s)
        if est:
            item["estimate"] = est
        estimated.append(item)
    bright_stars = [s for s in estimated if s.get("proper") or s.get("bayer")]

    note = ("温度/半径/质量为推算值，均带 method 与 confidence；质量基于主序假设，巨星/白矮星会明显偏离。"
            "HYG 的 lum 为 V 波段，半径与热光度先用 Flower(1996) 热改正换算（并设 −10 等 / 3000 R☉ 物理护栏）；"
            "距离未知（HYG 100000 pc 哨兵）的星不出热光度与半径。"
            "另附 radius_km / diameter_km / mass_kg / temp_c 统一单位字段，与 astro.json 同口径。")
    base_meta = {
        "source": src["meta"].get("source"),
        "url": src["meta"].get("url"),
        "license": src["meta"].get("license"),
        "mag_limit": src["meta"].get("mag_limit", 6.5),
        "estimate_note": note,
        "t_sun_k": T_SUN,
    }
    hyg_payload = {
        "meta": dict(base_meta, name="HYG v3.7 · 肉眼亮星全表（含估算物理量）",
                     count=len(estimated), parent_catalog="catalog-hyg.json",
                     selection="视星等 ≤ 6.5 且有唯一 HIP 编号的全部恒星"),
        "stars": estimated,
    }
    bright_payload = {
        "meta": dict(base_meta, name="HYG v3.7 · 有名字亮星（含估算物理量）",
                     count=len(bright_stars), parent_catalog="catalog-hyg-estimated.json",
                     selection="有专名(proper)或拜耳编号(bayer)的恒星"),
        "stars": bright_stars,
    }
    outputs = {
        # 全表 8870 含大量重复 method 文本，用紧凑 JSON 控制体积（约 6 MB）
        HYG_EST: json.dumps(hyg_payload, ensure_ascii=False, separators=(",", ":")) + "\n",
        OUT: json.dumps(bright_payload, ensure_ascii=False, indent=2) + "\n",
    }
    if args.check:
        for path, text in outputs.items():
            if not path.exists():
                print("[check] 输出不存在：", path)
                return 1
            if path.read_text(encoding="utf-8") != text:
                print("[check] 输出已过期，请重跑 estimate_stellar.py：", path)
                return 1
        print("[check] 输出最新：全表 %d 颗 / 亮星 %d 颗" % (len(estimated), len(bright_stars)))
        return 0

    changed = False
    for path, text in outputs.items():
        if path.exists() and path.read_text(encoding="utf-8") == text:
            print("[skip] 输出无变化：%s" % path.relative_to(ROOT))
            continue
        path.write_text(text, encoding="utf-8")
        print("[write] %s：%d 颗" % (path.relative_to(ROOT), len(estimated if path == HYG_EST else bright_stars)))
        changed = True
    if not changed:
        return 0
    n = sum(1 for s in estimated if "estimate" in s)
    print("[done] 全表 %d/%d 颗带估算值；亮星 %d 颗" % (n, len(estimated), len(bright_stars)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
