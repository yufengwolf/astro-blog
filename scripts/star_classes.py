"""star_classes.py — 统一恒星细分分类（天文学「颜色 + 演化阶段」口径）。

背景：HYG 亮星此前用数据源标签 `bright_star`（亮星）当分类，既非天文学
分类，也把 1512 颗恒星压成一个没信息量的桶。本模块把精档（astro.json 的
subtype 文本）与目录亮星（catalog-bright.json 的 spect 光谱型 + 光度级）
映射到同一套细分 key，供总览 chips / 卡片 badge / 详情页 / 对比页共用。

设计原则：
- 只有恒星（category=star）才细分；聚星系统（star_system）保留原大类，
  因为「双星/三合星」描述的是系统结构，不是单星演化阶段。
- 非恒星（行星/星系/星云…）原样返回其 category。
- 每个 key 都有 zh/en 双语名和一组配色，避免 i18n / CSS 漂移。
- 映射是纯函数、无副作用，可安全在 gen_pages.py 内重复调用。
"""

from __future__ import annotations

import re

# ---- 分类词表：key -> (中文, 英文, badge 颜色 RGBA) ----
# 颜色语义：蓝=高温、白=中高温、黄=太阳型、橙/红=低温；矮/巨/超巨按阶段加深。
STAR_CLASSES: dict[str, tuple[str, str, str]] = {
    "blue_main_sequence": ("蓝色主序星", "Blue main-sequence star", "rgba(74, 144, 217, 0.88)"),
    "white_main_sequence": ("白色主序星", "White main-sequence star", "rgba(196, 214, 232, 0.9)"),
    "yellow_dwarf":        ("黄矮星", "Yellow dwarf", "rgba(232, 201, 75, 0.9)"),
    "orange_dwarf":        ("橙矮星", "Orange dwarf", "rgba(224, 140, 60, 0.9)"),
    "red_dwarf":           ("红矮星", "Red dwarf", "rgba(200, 74, 74, 0.9)"),
    "blue_giant":          ("蓝巨星", "Blue giant", "rgba(56, 108, 200, 0.92)"),
    "white_giant":         ("白巨星", "White giant", "rgba(168, 190, 212, 0.92)"),
    "yellow_giant":        ("黄巨星", "Yellow giant", "rgba(214, 168, 48, 0.92)"),
    "orange_giant":        ("橙巨星", "Orange giant", "rgba(206, 112, 44, 0.92)"),
    "red_giant":           ("红巨星", "Red giant", "rgba(178, 56, 56, 0.92)"),
    "blue_supergiant":     ("蓝超巨星", "Blue supergiant", "rgba(38, 78, 180, 0.95)"),
    "yellow_supergiant":   ("黄超巨星", "Yellow supergiant", "rgba(190, 142, 32, 0.95)"),
    "red_supergiant":      ("红超巨星", "Red supergiant", "rgba(150, 38, 38, 0.95)"),
    "subgiant":            ("亚巨星", "Subgiant", "rgba(162, 122, 184, 0.9)"),
    "white_dwarf":         ("白矮星", "White dwarf", "rgba(223, 232, 255, 0.95)"),
    "neutron_star":        ("中子星", "Neutron star", "rgba(122, 122, 184, 0.95)"),
    "wolf_rayet":          ("沃尔夫-拉叶星", "Wolf-Rayet star", "rgba(150, 84, 190, 0.92)"),
    "luminous_blue_variable": ("高光度蓝变星", "Luminous blue variable", "rgba(74, 122, 210, 0.95)"),
    "variable_star":       ("变星", "Variable star", "rgba(176, 106, 168, 0.9)"),
    "star":                ("恒星", "Star", "rgba(224, 108, 0, 0.88)"),
}

# 精档 subtype 文本 → 细分 key。顺序即优先级（先匹配到的胜出）：
# 致密、特殊星优先；「红巨星（M7IIIe 变星）」这类含「变星」字样的必须先判颜色阶段。
_SUBTYPE_RULES: list[tuple[tuple[str, ...], str]] = [
    (("白矮星", "dwarf nova", "da2", "da4"), "white_dwarf"),
    (("中子星", "脉冲星", "磁星", "sgr", "pulsar"), "neutron_star"),
    (("沃尔夫", "wol", "wc", "wn"), "wolf_rayet"),
    (("高光度蓝变星", "lbv"), "luminous_blue_variable"),
    (("红特超巨星", "红超巨星", "橙黄特超巨星", "蓝白超巨星", "蓝超巨星",
      "黄白超巨星", "黄超巨星", "蓝白亮巨星"), "red_supergiant"),  # 细分见下方覆写
    (("红矮星", "dm1", "dm"), "red_dwarf"),
    (("黄矮星",), "yellow_dwarf"),
    (("橙矮星", "橙黄矮星"), "orange_dwarf"),
    (("蓝白主序星", "白主序星", "a 型主序星", "a型主序星", "a7v", "a9"), "white_main_sequence"),
    (("蓝超巨星", "蓝白超巨星", "蓝白亮巨星"), "blue_supergiant"),
    (("黄白超巨星", "黄超巨星"), "yellow_supergiant"),
    (("红巨星",), "red_giant"),
    (("橙巨星",), "orange_giant"),
    (("黄巨星",), "yellow_giant"),
    (("蓝白巨星", "蓝巨星", "白巨星"), "blue_giant"),
    (("黄次巨星", "亚巨星", "蓝白亚巨星"), "subgiant"),
    (("食双星", "食变星", "耀星", "变星", "by dra"), "variable_star"),
    (("主序星",), "star"),
]

# 上面把超巨星聚成一条是为了处理优先级，这里按颜色再做一次精确覆写。
_SUPG_RULES: list[tuple[tuple[str, ...], str]] = [
    (("红特超巨星", "橙黄特超巨星", "红超巨星"), "red_supergiant"),
    (("黄白超巨星", "黄超巨星"), "yellow_supergiant"),
    (("蓝白超巨星", "蓝超巨星", "蓝白亮巨星"), "blue_supergiant"),
]

# 光谱型首字母 -> 颜色族
_SPECTRAL_FAMILY = {
    "O": "blue", "B": "blue", "WR": "wolf_rayet", "W": "wolf_rayet",
    "A": "white", "F": "white", "G": "yellow", "K": "orange", "M": "red",
    "D": "white_dwarf", "DA": "white_dwarf", "DB": "white_dwarf",
    "C": "red", "S": "red", "N": "red", "R": "red",
}

_FAMILY_DWARF = {
    "blue": "blue_main_sequence", "white": "white_main_sequence",
    "yellow": "yellow_dwarf", "orange": "orange_dwarf", "red": "red_dwarf",
}
_FAMILY_GIANT = {
    "blue": "blue_giant", "white": "white_giant",
    "yellow": "yellow_giant", "orange": "orange_giant", "red": "red_giant",
}
_FAMILY_SUPER = {
    "blue": "blue_supergiant", "white": "yellow_supergiant",
    "yellow": "yellow_supergiant", "orange": "red_supergiant", "red": "red_supergiant",
}


def class_of_object(o: dict) -> str:
    """精档天体 -> 细分 key（非恒星原样返回 category）。"""
    cat = o.get("category", "star")
    if cat != "star":
        return cat
    sub = (o.get("subtype") or "").lower()
    if not sub:
        # 无 subtype 时退回光谱型解析（如只有 spectral_type 的对象）
        sp = (o.get("spectral_type") or "").strip().upper()
        return class_of_spectral(sp) if sp else "star"
    for kws, key in _SUBTYPE_RULES:
        if any(kw in sub for kw in kws):
            if key == "red_supergiant":  # 超巨星按颜色精确覆写
                for skws, skey in _SUPG_RULES:
                    if any(kw in sub for kw in skws):
                        return skey
            return key
    return "star"


def class_of_spectral(spect: str) -> str:
    """HYG 光谱型字符串 -> 细分 key。

    支持 'G2V' / 'M1.5III' / 'B8Ia' / 'F5IV-V' / 'WC' / 'A0m...' 等写法。
    光度级取第一个出现的罗马数字串；没有光度级的化学特殊星（Am/Ap）按
    主序星处理（它们是 A 型主序星的光谱异常子类）。
    """
    sp = (spect or "").strip().upper()
    if not sp:
        return "star"
    m = re.match(r"^([A-Z]{1,2})", sp)
    if not m:
        return "star"
    letter = m.group(1)
    if letter in ("WC", "WN", "WR"):
        return "wolf_rayet"
    if letter in ("DA", "DB", "DQ", "DZ"):
        return "white_dwarf"
    family = _SPECTRAL_FAMILY.get(letter)
    if family is None:
        # 单字母兜底（个别罕见光谱型）
        family = _SPECTRAL_FAMILY.get(letter[:1], "white")
    if family == "wolf_rayet":
        return "wolf_rayet"
    if family == "white_dwarf":
        return "white_dwarf"
    # 光度级：I/II 超巨、III 巨、IV 亚巨、V 主序；复合如 IV-V / Iab 取首个
    lum = re.search(r"(IV|I+|V)", sp[1:])
    lvl = lum.group(1) if lum else "V"
    # III / IV 都以 I 开头，必须排在 I/II 之前，否则巨星与亚巨星会被超巨星吞掉
    if lvl == "III":
        return _FAMILY_GIANT.get(family, "star")
    if lvl == "IV":
        return "subgiant"
    if lvl.startswith("I"):   # I / II / Ia / Ib / Iab 等亮巨星与超巨星
        return _FAMILY_SUPER.get(family, "star")
    return _FAMILY_DWARF.get(family, "star")


def class_of_bright(s: dict) -> str:
    """目录亮星 -> 细分 key。"""
    return class_of_spectral(s.get("spect") or "")


def zh(key: str, fallback: str = "天体") -> str:
    return STAR_CLASSES.get(key, (fallback, "", ""))[0]


def en(key: str, fallback: str = "Object") -> str:
    return STAR_CLASSES.get(key, ("", fallback, ""))[1]


def color(key: str, fallback: str = "rgba(136,136,136,0.85)") -> str:
    return STAR_CLASSES.get(key, ("", "", fallback))[2]


def names(key: str) -> tuple[str, str]:
    """任意分类 key（细分或大类）-> (中文, 英文)。大类回落到通用名表。"""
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
