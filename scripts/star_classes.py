"""star_classes.py — 统一恒星分类（一维「演化阶段」口径，2027-01-01 用户定案）。

背景：此前按「颜色 × 演化阶段」切了 20 个桶（橙巨星 / 白巨星 / 红矮星…），
HYG 光谱型精度撑不起二维细分，且造成颜色错标、维度交叉（变星混入演化阶段）。
现收成一维：主序星 / 亚巨星 / 巨星 / 超巨星 / 白矮星 / 中子星 / 沃尔夫-拉叶星 /
高光度蓝变星 / 变星 / 恒星（兜底）；颜色只作展示副标（color_zh），不进筛选键。

设计原则：
- 只有恒星（category=star）才细分；聚星系统（star_system）保留原大类。
- 非恒星（行星/星系/星云…）原样返回其 category。
- 光谱型没写光度级时，用推算半径（estimate.radius_sun）定阶段：
  R < 3 R☉ → 主序；3–8 → 亚巨星；8–60 → 巨星；≥60 → 超巨星；
  无推算半径才回退主序星（HYG 仅个位数）。
- 映射是纯函数、无副作用，可安全在 gen_pages.py 内重复调用。
"""

from __future__ import annotations

import re

# ---- 分类词表：key -> (中文, 英文, badge 颜色 RGBA) ----
# 一维演化阶段：主序 / 亚巨 / 巨 / 超巨 / 白矮 / 中子星 / WR / LBV / 变星 / 兜底
STAR_CLASSES: dict[str, tuple[str, str, str]] = {
    "main_sequence": ("主序星", "Main-sequence star", "rgba(74, 144, 217, 0.88)"),
    "subgiant":      ("亚巨星", "Subgiant", "rgba(162, 122, 184, 0.9)"),
    "giant":         ("巨星", "Giant star", "rgba(206, 112, 44, 0.92)"),
    "supergiant":    ("超巨星", "Supergiant", "rgba(150, 38, 38, 0.95)"),
    "white_dwarf":   ("白矮星", "White dwarf", "rgba(223, 232, 255, 0.95)"),
    "neutron_star":  ("中子星", "Neutron star", "rgba(122, 122, 184, 0.95)"),
    "wolf_rayet":    ("沃尔夫-拉叶星", "Wolf-Rayet star", "rgba(150, 84, 190, 0.92)"),
    "luminous_blue_variable": ("高光度蓝变星", "Luminous blue variable", "rgba(74, 122, 210, 0.95)"),
    "variable_star": ("变星", "Variable star", "rgba(176, 106, 168, 0.9)"),
    "star":          ("恒星", "Star", "rgba(224, 108, 0, 0.88)"),
}

# 精档 subtype 文本 → 一维 key。顺序即优先级：致密/特殊星最先，超巨星先于巨星，
# 亚巨星先于巨星；「红巨星（M7IIIe 变星）」归巨星（变星维度不再参与分类）。
_SUBTYPE_RULES: list[tuple[tuple[str, ...], str]] = [
    (("白矮星", "dwarf nova", "da2", "da4"), "white_dwarf"),
    (("中子星", "脉冲星", "磁星", "pulsar"), "neutron_star"),
    (("沃尔夫", "wc", "wn"), "wolf_rayet"),
    (("高光度蓝变星", "lbv"), "luminous_blue_variable"),
    (("特超巨星", "超巨星"), "supergiant"),
    (("亚巨星", "次巨星"), "subgiant"),
    (("巨星",), "giant"),
    (("主序星", "矮星", "金属线星"), "main_sequence"),
    (("食双星", "食变星", "耀星", "变星", "by dra"), "variable_star"),
]

# 光谱首字母 → 颜色族（仅用于展示副标，不参与分类）
_SPECTRAL_FAMILY = {"O", "B", "A", "F", "G", "K", "M", "C", "S", "N", "R"}

_SPECTRAL_COLOR_ZH = {
    "O": "蓝色", "B": "蓝白色", "A": "白色", "F": "黄白色",
    "G": "黄色", "K": "橙色", "M": "红色",
    "C": "红色", "S": "红色", "N": "红色", "R": "红色",
}
_SPECTRAL_COLOR_EN = {
    "O": "blue", "B": "blue-white", "A": "white", "F": "yellow-white",
    "G": "yellow", "K": "orange", "M": "red",
    "C": "red", "S": "red", "N": "red", "R": "red",
}


def _color_letter(spect: str) -> str:
    sp = (spect or "").strip().upper()
    if not sp:
        return ""
    if sp.startswith("W"):
        return "B"
    if re.match(r"^D[ABQZOCX]", sp):
        return "B"
    m = re.match(r"^D?([OBAFGKMCSNR])", sp)
    return m.group(1) if m else ""

# MK 光度级：Ia/Ib/Iab → 超巨星（II 亮巨星并入巨星，III 巨星，IV 亚巨星，V 主序）
_LUM_TO_STAGE = {
    "IAB": "supergiant", "IA": "supergiant", "IB": "supergiant",
    "II": "giant", "III": "giant", "IV": "subgiant", "V": "main_sequence",
}
# 光谱串里识别光度级（长的先匹配；"III" 不能被 "II" 抢先、"IV" 不能被 "I" 抢先）
_LUM_RE = re.compile(r"(IAB|IA|IB|III|II|IV|V)")
# 没有光度级时的推算半径阈值（R☉），由 HYG 显式标了光度级的样本校准：
# V 中位 2.4 / IV 中位 3.3 / III 中位 14.6 / Ia–II 中位 27–47。
_R_MAIN_MAX = 3.0
_R_SUBGIANT_MAX = 8.0
_R_GIANT_MAX = 60.0


def color_zh(spect: str) -> str:
    """光谱型 → 颜色中文名（展示副标用，如「白色」「橙色」；未知返回空串）。"""
    return _SPECTRAL_COLOR_ZH.get(_color_letter(spect), "")


def color_zh_en(spect: str) -> str:
    """光谱型 → 颜色英文名（data-en 用）。"""
    return _SPECTRAL_COLOR_EN.get(_color_letter(spect), "")


def _stage_by_radius(r_sun: float | None) -> str:
    """无光度级时按推算半径定阶段；无推算值回退主序星。"""
    if r_sun is None:
        return "main_sequence"
    if r_sun < _R_MAIN_MAX:
        return "main_sequence"
    if r_sun < _R_SUBGIANT_MAX:
        return "subgiant"
    if r_sun < _R_GIANT_MAX:
        return "giant"
    return "supergiant"


def class_of_object(o: dict) -> str:
    """精档天体 -> 一维 key（非恒星原样返回 category）。"""
    cat = o.get("category", "star")
    if cat != "star":
        return cat
    sub = (o.get("subtype") or "").lower()
    if not sub:
        sp = (o.get("spectral_type") or "").strip().upper()
        return class_of_spectral(sp) if sp else "star"
    for kws, key in _SUBTYPE_RULES:
        if any(kw in sub for kw in kws):
            return key
    # subtype 里只有英文光谱码（如 dM1e）：按光谱型解析兜底
    if re.search(r"[OBAFGKM]\d", sub.upper()):
        return class_of_spectral(sub.upper())
    return "star"


def class_of_spectral(spect: str, radius_sun: float | None = None) -> str:
    """HYG 光谱型字符串 -> 一维 key。

    支持 'G2V' / 'M1.5III' / 'B8Ia' / 'F5IV-V' / 'WC' / 'A4:p' 等写法。
    有光度级按 MK 光度级：Ia/Ib/Iab → 超巨星，II/III → 巨星，IV → 亚巨星，V → 主序。
    没有光度级时用推算半径定阶段（见 _stage_by_radius），避免把巨星误当主序星。
    """
    sp = (spect or "").strip().upper()
    if not sp:
        return "star"
    # 白矮星光谱型 D A/B/Q/Z/O/C/X…（DA2、DB4 等）
    if re.match(r"^D[ABQZOCX]", sp):
        return "white_dwarf"
    # dM1e 这类红矮星常被写成 DM1E，去掉前导 D 再按 M 型解析
    if re.match(r"^DM\d", sp):
        sp = sp[1:]
    m = re.match(r"^([A-Z]{1,2})", sp)
    if not m:
        return "star"
    letter = m.group(1)
    if letter in ("WC", "WN", "WR") or re.match(r"^W[CNOR]", sp):
        return "wolf_rayet"
    tail = sp[m.end():]
    lum = _LUM_RE.search(tail)
    if lum:
        return _LUM_TO_STAGE.get(lum.group(1), "main_sequence")
    if letter[:1] not in _SPECTRAL_FAMILY:
        return "star"
    return _stage_by_radius(radius_sun)


def has_luminosity_class(spect: str) -> bool:
    """光谱型是否写明了 MK 光度级（III/IV/V/Ia…）。"""
    sp = (spect or "").strip().upper()
    if not sp:
        return False
    m = re.match(r"^([A-Z]{1,2})", sp)
    if not m:
        return False
    return bool(_LUM_RE.search(sp[m.end():]))


def _estimate_value(s: dict, key: str):
    e = (s.get("estimate") or {}).get(key) or {}
    v = e.get("value")
    return v if isinstance(v, (int, float)) else None


def class_of_bright(s: dict) -> str:
    """目录星（亮星 / HYG 全表） -> 一维 key。"""
    return class_of_spectral(s.get("spect") or "", _estimate_value(s, "radius_sun"))


def zh(key: str, fallback: str = "天体") -> str:
    return STAR_CLASSES.get(key, (fallback, "", ""))[0]


def en(key: str, fallback: str = "Object") -> str:
    return STAR_CLASSES.get(key, ("", fallback, ""))[1]


def color(key: str, fallback: str = "rgba(136,136,136,0.85)") -> str:
    return STAR_CLASSES.get(key, ("", "", fallback))[2]


def names(key: str) -> tuple[str, str]:
    """任意分类 key（演化阶段或大类）-> (中文, 英文)。大类回落到通用名表。"""
    if key in STAR_CLASSES:
        return STAR_CLASSES[key][0], STAR_CLASSES[key][1]
    return _GENERAL_NAMES.get(key, (key, key))


_GENERAL_NAMES: dict[str, tuple[str, str]] = {
    "star_system": ("聚星系统", "Multiple Star System"),
    "planet": ("行星", "Planet"), "dwarf_planet": ("矮行星", "Dwarf planet"),
    "moon": ("卫星", "Moon"), "asteroid": ("小行星", "Asteroid"),
    "exoplanet": ("系外行星", "Exoplanet"), "black_hole": ("黑洞", "Black hole"),
    "nebula": ("星云", "Nebula"), "galaxy": ("星系", "Galaxy"),
    "cluster": ("星团", "Cluster"), "structure": ("大尺度结构", "Large-scale structure"),
    "comet": ("彗星", "Comet"), "star": ("恒星", "Star"),
}


def is_star_class(key: str) -> bool:
    return key in STAR_CLASSES
