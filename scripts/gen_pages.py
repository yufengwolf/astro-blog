#!/usr/bin/env python3
"""gen_pages.py — 从 docs/data/astro.json 生成站点页面。

产物（纯静态站点，直接生成到 site/，不依赖 MkDocs）：
  site/index.html        首页天体总览（搜索/筛选/排序工具页，卡片预渲染）
  site/compare/index.html    天体对比页
  site/data/index.html       数据集下载页
  site/data/details-manifest.json    详情分片清单（id → 按需加载文件）
  site/data/details-objects.json     287 个精档天体的详情 HTML 片段
  site/data/details-catalog-<key>.json 亮星详情分片（按光谱分类拆分）
  site/data/astro_flat.csv       扁平 CSV（数据集下载用）
  site/js/i18n-data.js           全站双语数据（天体名 / 分类 / 简介，按 id 索引）
  site/search-index.json         全站轻量搜索索引（名称 / 分类 / 简介）
  site/sitemap.xml               核心页面站点地图

卡片详情不再生成独立页面：点击卡片或搜索结果显示数据型大弹窗，内容按需从
details-manifest.json 和对应分片懒加载。旧 /objects/<id>/、/catalog/<id>/ 链接
由 docs/_redirects 跳转到 /?object=<id> 并自动打开弹窗。
内容约定：仓库根 articles/<slug>.md 的正文会被合成进详情弹窗（astro.json 的 article 字段）。
用法：python gen_pages.py [--root DIR] [--check]
  --check  只校验产物与 JSON 是否同步（不写盘），不同步则退出码 1
"""
import argparse
import csv
import hashlib
import io
import json
import math
import re
import shutil
import sys
from html import escape as html_escape
from pathlib import Path

import markdown as md_lib

sys.path.insert(0, str(Path(__file__).resolve().parent))
import star_classes as SC   # 统一天文细分分类（精档 subtype / 亮星 spect 共用）

REPO_URL = "https://github.com/yufengwolf/astro-blog"

# 数据层自由文本英文译稿（按 id + 字段索引）。文件不存在时双语功能自动退化为中文，
# 译稿由 scripts/translate_fields.py 生成/增量维护，属可审阅数据、进 git。
FIELD_EN_FILE = Path(__file__).resolve().parent.parent / "docs/data/i18n_fields.json"


def load_field_en():
    try:
        return json.loads(FIELD_EN_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"objects": {}, "meta": {}}


FIELD_EN = load_field_en()


def en_attr(en):
    """生成 data-en 属性；无译稿时返回空串（该单元保持中文，由 i18n 词表兜底）。"""
    if not en:
        return ""
    return f' data-en="{html_escape(str(en), quote=True)}"'


def fen(oid, field):
    return (FIELD_EN.get("objects", {}).get(oid) or {}).get(field)

# 页面版本戳：每次数据/贴图/页面布局批量更新时递增，用于访客（和自己）判断浏览器是否缓存了旧版
VERSION = "2.18"
# 首页每页卡片数：首屏只预渲染第一页，其余由 cards.json 索引 + 分片按需注入 DOM
PAGE_SIZE = 48
CARD_CHUNK_SIZE = 300
DETAIL_CHUNK_SIZE = 500
VERIFIED = "2026-10-24"
VERIFIED = "2026-10-24"
SUP = str.maketrans("0123456789-", "⁰¹²³⁴⁵⁶⁷⁸⁹⁻")
# ---- HYG 亮星：拜耳三字母缩写还原 + 专名/二十八宿中文映射 ----
PROPER_ZH_FILE = Path(__file__).resolve().parent.parent / "docs/data/proper_zh.json"
ASTERISM_ZH_FILE = Path(__file__).resolve().parent.parent / "docs/data/asterism_zh.json"
def _load_zh(path, key):
    try:
        return json.loads(path.read_text(encoding="utf-8")).get(key, {})
    except (OSError, ValueError):
        return {}

PROPER_ZH = _load_zh(PROPER_ZH_FILE, "proper")
HIP_ZH = _load_zh(PROPER_ZH_FILE, "hip")
ASTERISM_ZH = _load_zh(ASTERISM_ZH_FILE, "stars")
BAYER_GREEK = {
    "Alp": "α", "Bet": "β", "Gam": "γ", "Del": "δ", "Eps": "ε", "Zet": "ζ",
    "Eta": "η", "The": "θ", "Iot": "ι", "Kap": "κ", "Lam": "λ", "Mu": "μ",
    "Nu": "ν", "Xi": "ξ", "Omi": "ο", "Pi": "π", "Rho": "ρ", "Sig": "σ",
    "Tau": "τ", "Ups": "υ", "Phi": "φ", "Chi": "χ", "Psi": "ψ", "Ome": "ω",
}
BAYER_SUP = "⁰¹²³⁴⁵⁶⁷⁸⁹"

# ---- 总览筛选分组：IAU 88 星座 / 31 古天区 / 318 星官（由 build_sky_groups.py 生成）----
SKY_GROUPS_FILE = Path(__file__).resolve().parent.parent / "docs/data/sky-groups.json"
SKY_GROUPS = json.loads(SKY_GROUPS_FILE.read_text(encoding="utf-8")) if SKY_GROUPS_FILE.exists() \
    else {"constellations": [], "xiu": [], "asterisms": []}
CON_CONSTS = {c["abbr"]: c for c in SKY_GROUPS["constellations"]}
XIU_ROWS = SKY_GROUPS["xiu"]           # 31 古天区（三垣 + 二十八宿）
XIU_META = {r["key"]: r for r in XIU_ROWS}
ASTERISMS = SKY_GROUPS.get("asterisms", [])
AST_META = {a["id"]: a for a in ASTERISMS}
XIU_OF_HIP = SKY_GROUPS.get("hip_region", {})
XIU_OF_OBJ = SKY_GROUPS.get("obj_region", {})
AST_OF_HIP = SKY_GROUPS.get("hip_asterism", {})
AST_OF_OBJ = SKY_GROUPS.get("obj_asterism", {})
XIU_ORDER_KEYS = [r["key"] for r in XIU_ROWS]
SKY_INTROS_FILE = Path(__file__).resolve().parent.parent / "docs/data/sky-intros.json"
SKY_INTROS = json.loads(SKY_INTROS_FILE.read_text(encoding="utf-8")) if SKY_INTROS_FILE.exists() \
    else {"asterisms": {}, "regions": {}, "constellations": {}}
INTRO_AST = SKY_INTROS.get("asterisms", {})
INTRO_REG = SKY_INTROS.get("regions", {})
INTRO_CON = SKY_INTROS.get("constellations", {})


def sky_of_object(o):
    """精档天体 → (星座 abbr 或 None, 古天区 key 或 None, 星官 id 或 None)。"""
    con = o.get("constellation")
    abbr = None
    if con:
        for k, c in CON_CONSTS.items():
            if c["zh"] == con:
                abbr = k
                break
    xiu = XIU_OF_OBJ.get(o["id"])
    if not xiu:
        for x in XIU_ORDER_KEYS:
            if (o.get("name") or "").startswith(x + "宿"):
                xiu = x
                break
    return abbr, xiu, AST_OF_OBJ.get(o["id"])



def sky_of_star(s):
    """目录星（HYG）→ (星座 abbr 或 None, 古天区 key 或 None, 星官 id 或 None)。"""
    abbr = s.get("con") if s.get("con") in CON_CONSTS else None
    hip_s = str(s["hip"]) if s.get("hip") is not None else None
    return abbr, XIU_OF_HIP.get(hip_s), AST_OF_HIP.get(hip_s)


def sky_intro_block(abbr, reg, ast_id, con_zh, con_en, star_zh=None, star_en=None):
    """详情弹窗的「星官 / 古天区 / 星座」双语背景简介（静态固化，无运行时 API）。

    中国星官优先；无星官归属时退回古天区；再无则给 IAU 西方星座简介。
    结构化归属句由站内数据拼装，文化背景段由 gen_sky_intros.py 生成，两者均不编造恒星物理参数。
    """
    intro = None
    if ast_id and INTRO_AST.get(ast_id):
        intro, head_zh, head_en = INTRO_AST[ast_id], "星官与天区简介", "Asterism & Sky Region"
    elif reg and INTRO_REG.get(reg):
        intro, head_zh, head_en = INTRO_REG[reg], "古天区简介", "Chinese Sky Region"
    elif abbr and INTRO_CON.get(abbr):
        intro, head_zh, head_en = INTRO_CON[abbr], "星座简介", "Constellation Background"
    else:
        return []
    who_zh, who_en = star_zh or "本星", star_en or "This star"
    ast_meta = AST_META.get(ast_id) or {}
    reg_meta = XIU_META.get(reg) or {}
    ast_zh = ast_meta.get("display") or ""
    ast_en = ast_meta.get("en") or ast_meta.get("pinyin") or ""
    reg_zh, reg_en = reg_meta.get("zh") or "", reg_meta.get("en") or ""
    if ast_id and ast_zh:
        line_zh = f"{who_zh}属{reg_zh}「{ast_zh}」星官，西方记作{con_zh}。"
        line_en = (f"{who_en} belongs to the {ast_en or 'Chinese'} asterism in the {reg_en}; "
                   f"in Western astronomy it is {con_en}.")
    elif reg and reg_zh:
        line_zh = f"{who_zh}位于古天区「{reg_zh}」，西方记作{con_zh}。"
        line_en = (f"{who_en} lies in the Chinese sky region of {reg_en}; "
                   f"in Western astronomy it is {con_en}.")
    else:
        line_zh = f"{who_zh}位于{con_zh}，不属于中国传统三垣二十八宿天区。"
        line_en = (f"{who_en} lies in {con_en} and has no assigned traditional "
                   f"Chinese sky region in this catalogue.")
    q = lambda x: html_escape(x, quote=True)
    return [
        '<section class="obj-intro-block">',
        f'  <h2 data-en="{q(head_en)}">{head_zh}</h2>',
        f'  <p data-en="{q(line_en)}">{q(line_zh)}</p>',
        f'  <p data-en="{q(intro["en"])}">{q(intro["zh"])}</p>',
        '</section>',
        '',
    ]


def bayer_label(bayer):
    """HYG 拜耳缩写还原为希腊字母 + 上标数字：Chi -> χ，Pi-2 -> π²。"""
    if not bayer:
        return ""
    base, sep, num = bayer.partition("-")
    greek = BAYER_GREEK.get(base)
    if greek is None:
        return bayer
    if sep and num.isdigit() and 1 <= int(num) <= 9:
        return greek + BAYER_SUP[int(num)]
    return greek


def bright_names(s):
    """亮星命名四元组：(中文名, 英文名, 星座行中文, 星座行英文)。"""
    proper = s.get("proper") or ""
    zh_con = s.get("con_zh") or s.get("con") or "—"
    en_con = s.get("con") or "—"
    hip = str(s.get("hip") or "")
    bayer = bayer_label(s.get("bayer") or "")
    # 中文优先星宿/星官名：HIP 精定位 > 专名中文译名 > 传统星官名 > 星座+拜耳
    zh_name = HIP_ZH.get(hip) or PROPER_ZH.get(proper.lower()) or (
        ASTERISM_ZH.get(hip) or {}).get("name")
    if zh_name:
        name = zh_name
    elif bayer:
        name = f"{zh_con}座 {bayer}"
    else:
        name = f"{zh_con}座 HIP {hip}"
    if proper:
        name_en = proper
    elif bayer:
        name_en = f"{bayer} {en_con}"
    else:
        name_en = f"HIP {hip} ({en_con})"
    con_line = f"{zh_con}座 {bayer}" if bayer else f"{zh_con}座"
    con_en_line = f"{bayer} {en_con}" if bayer else en_con
    return name, name_en, con_line, con_en_line

CAT_ZH = {"star": "恒星", "star_system": "聚星系统", "planet": "行星", "dwarf_planet": "矮行星",
          "moon": "卫星", "asteroid": "小行星", "exoplanet": "系外行星",
          "black_hole": "黑洞", "nebula": "星云", "galaxy": "星系",
          "cluster": "星团", "structure": "大尺度结构", "comet": "彗星"}
# 恒星细分类型（黄矮星/红巨星/白矮星/中子星…）由 star_classes.py 单一事实源派生，
# 避免这里与映射模块两处硬编码漂移。
for _k, (_zh, _en, _color) in SC.STAR_CLASSES.items():
    CAT_ZH[_k] = _zh
# ---- 展示单位基准 ----
# 底层 astro.json 一律存 SI/天文基本单位（km / kg / W / ℃ 等效值），radius_km 存的是
# **半径**（已抽样核对：m42 半径 12 光年、note 明写「直径约 24 光年」；黑洞 note
# 明写「史瓦西半径约 128 AU」）。展示层统一换算成「直径 = 2 × 半径」，零数据迁移。
R_SUN_KM = 695700.0
M_SUN_KG = 1.9884e30
L_SUN_W = 3.828e26
R_EARTH_KM = 6371.0
M_EARTH_KG = 5.9722e24
AU_KM = 1.496e8
LY_KM = 9.4607e12            # 1 光年（km）
D_SUN_KM = 2 * R_SUN_KM
D_EARTH_KM = 2 * R_EARTH_KM
# 主单位阈值：直径超过 1e12 km（≈0.106 光年）改用光年，避免出现 13 位 km 数字
DIAM_LY_MIN_KM = 1e12
# 辅单位基准阈值：直径 ≥ 半个太阳直径用「× 太阳直径」，否则用「× 地球直径」；
# 质量 ≥ 0.01 M☉ 用 M☉，否则用 M⊕。纯按量级，不再按 category 硬编码主单位。
DIAM_SUN_MIN_KM = 0.5 * D_SUN_KM
MASS_SUN_MIN_KG = 0.01 * M_SUN_KG
# 延展天体：以光年计径、参与对比页时按「全幅=等效球径」绘制（非真实形状，示意）
EXT_CATS = {"nebula", "galaxy", "cluster", "structure"}
# ---- 整卡星空背景：仅对类圆规则球体生效，按类别配色分组 + 按 id 稳定分配底图 ----
# 排除星云/星系/星团/大尺度结构及不规则小天体（小行星/彗星）。
SKY_EXCLUDE_CATS = EXT_CATS | {"asteroid", "comet"}
SKY_GROUP_BY_CAT = {"planet": "planet", "moon": "moon", "dwarf_planet": "dwarf",
                    "black_hole": "blackhole", "star_system": "system"}
SKY_BG_COUNT = 16
SKY_FIXED_BG = {"sun": 1}        # 太阳沿用已调好的 sun-sky-03
# ---- 整卡图片铺底：NASA 星系扩图 + cosmic-hanzi 亮星 AI 卡图 ----
PHOTO_BG_DIR = FIELD_EN_FILE.parent.parent / "assets/backgrounds"
BRIGHT_BG_DIR = FIELD_EN_FILE.parent.parent / "assets/bright"
AI_STAR_DIR = FIELD_EN_FILE.parent.parent / "assets/catalog/ai"


def card_photo_attrs(oid, cat, image_source, hero=False):
    """有整卡图产物时返回 (类名, --card-sky 内联样式)，否则空。

    hero=True 时仅放行 NASA 星系/星云扩图与深空整卡，亮星与黑洞 AI 卡图
    只用于总览卡片，避免弹窗影像署名与宽幅裁切失配。
    """
    if (cat == "galaxy" and image_source == "nasa"
            and (PHOTO_BG_DIR / ("galaxy-%s.webp" % oid)).exists()):
        return (" astro-card--photo",
                ' style="--card-sky:url(\'/assets/backgrounds/galaxy-%s.webp\')"' % oid)
    if (cat == "nebula" and image_source == "nasa"
            and (PHOTO_BG_DIR / ("nebula-%s.webp" % oid)).exists()):
        return (" astro-card--photo astro-card--nebula",
                ' style="--card-sky:url(\'/assets/backgrounds/nebula-%s.webp\')"' % oid)
    if (PHOTO_BG_DIR / ("deepsky-%s.webp" % oid)).exists():
        return (" astro-card--photo astro-card--deepsky",
                ' style="--card-sky:url(\'/assets/backgrounds/deepsky-%s.webp\')"' % oid)
    if (not hero and (oid.startswith("hip_") or cat in ("star", "star_system"))
            and (BRIGHT_BG_DIR / ("%s.webp" % oid)).exists()):
        return (" astro-card--photo astro-card--aiphoto",
                ' style="--card-sky:url(\'/assets/bright/%s.webp\')"' % oid)
    if (not hero and cat == "black_hole"
            and (BRIGHT_BG_DIR / ("%s.webp" % oid)).exists()):
        return (" astro-card--photo astro-card--aiphoto",
                ' style="--card-sky:url(\'/assets/bright/%s.webp\')"' % oid)
    return ("", "")


def ai_star_tex(oid, tex, mag=None):
    """按亮度档 + id 稳定哈希从 27 张豆包 AI 星体圆盘池中取图。

    未生成时回退旧 9 类共享模板，保证构建在素材缺失时仍可完成。
    """
    tex = tex or "white"
    try:
        mag = float(mag)
    except (TypeError, ValueError):
        mag = 5.0
    tier = 0 if mag < 4.5 else (1 if mag < 5.5 else 2)
    h = hashlib.blake2b(str(oid).encode("utf-8"), digest_size=4).digest()
    variant = (tier + int.from_bytes(h, "big") % 3) % 3
    name = "%s-a%d.webp" % (tex, variant)
    return ("assets/catalog/ai/" + name) if (AI_STAR_DIR / name).exists() else ("assets/catalog/%s.webp" % tex)


def card_sky_class(oid, cls):
    """返回整卡星空背景类名；非规则天体返回空串。"""
    if cls in SKY_EXCLUDE_CATS:
        return ""
    group = SKY_GROUP_BY_CAT.get(cls, "star")
    if oid in SKY_FIXED_BG:
        idx = SKY_FIXED_BG[oid]
    else:
        h = hashlib.blake2b(str(oid).encode("utf-8"), digest_size=4).digest()
        idx = int.from_bytes(h, "big") % SKY_BG_COUNT
    extra = " card-sky-sun" if oid == "sun" else ""
    return " astro-card--sky%s sky-%s sky-bg-%d" % (extra, group, idx)

# 只有实体固态/流体天体展示平均密度（黑洞/星云/星系等无意义）
DENSITY_CATS = {"planet", "dwarf_planet", "moon", "asteroid", "comet"}
# 有「表面温度」概念的类别：温度主单位统一 K，这些类别额外括注 ℃
SURFACE_TEMP_CATS = DENSITY_CATS | {"exoplanet"}
# 展示顺序（首页分类下拉 / 404 hero / 总表分类列）
# 恒星细分排在前（按光谱型从热到冷、矮→巨→超巨），其余大类随后。
# 只对实际有天体的 key 生成 chip，未命中的细分不会出现在筛选栏。
CAT_ORDER = tuple(SC.STAR_CLASSES.keys()) + (
    "star_system", "planet", "dwarf_planet", "moon", "galaxy", "nebula",
    "cluster", "black_hole", "structure", "asteroid", "comet", "exoplanet")
# 恒星口径天体：聚星系统父卡（多星系统）物理量与展示同恒星（质量 M☉ / 光度 / 光谱型等）
STAR_LIKE = {"star", "star_system"}


def sup(n):
    return str(n).translate(SUP)


def sci(v, digits=3):
    """科学计数法（Unicode 上标），用于量级极端的物理量（白矮星表面重力、
    脉冲星逃逸速度、10⁶ K 级温度、千倍太阳半径等）。"""
    if v == 0:
        return "0"
    e = math.floor(math.log10(abs(v)))
    m = v / 10 ** e
    return f"{m:.{digits}g}×10{sup(e)}"


def num3(v):
    """中段值（1e-3 ~ 1e3）用普通计数法，极端值用科学计数法——
    与 astro-compare.js / compare.js 的 num3() 保持一致。"""
    if v == 0:
        return "0"
    if 1e-3 <= abs(v) < 1e3:
        return f"{v:.3g}"
    return sci(v)


def fmt_mass(kg, cat=None, compact=False):
    """质量：主单位一律 kg 科学计数；辅单位按量级给 M☉ / M⊕。

    compact=True 用于首页卡片、总表、SEO description 等空间有限处（只给主单位）。
    改单位规则时只需改本函数：对比页不再自己实现，改读 payload 里的 mass_text。
    """
    if kg is None:
        return None
    main = f"{sci(kg)} kg"
    if compact:
        return main
    if kg >= MASS_SUN_MIN_KG:
        return f"{main}（{num3(kg / M_SUN_KG)} M☉）"
    return f"{main}（{num3(kg / M_EARTH_KG)} M⊕）"


def size_label(cat):
    """展示口径统一为「直径」；黑洞是事件视界，延展天体是等效球径。"""
    if cat == "black_hole":
        return "事件视界直径"
    if cat in EXT_CATS:
        return "直径（等效球径）"
    if cat in STAR_LIKE:
        return "直径"
    return "平均直径"


def fmt_diameter(r, cat=None, compact=False):
    """半径(km) → 直径展示：主单位按量级（km / 光年），辅单位保留专业倍数。

    - d ≥ 1e12 km → 光年（星云/星系/大尺度结构，不给 km 辅单位：13 位数字无意义）
    - 其余 → km（≥1e9 用科学计数，≥1000 千分位整数，更小保留 1 位小数）
    - 辅单位：黑洞给 AU；直径 ≥ 0.5 D☉ 给「× 太阳直径」；否则「× 地球直径」
    底层 radius_km 保持半径原值不变，对比页 payload 也仍传 radius（半径比 = 直径比）。
    """
    if r is None:
        return None
    d = 2 * r
    if d >= DIAM_LY_MIN_KM:
        ly = d / LY_KM
        return f"{ly:,.0f} 光年" if ly >= 100 else f"{num3(ly)} 光年"
    if d >= 1e9:
        main = f"{sci(d)} km"
    elif d >= 1000:
        main = f"{d:,.0f} km"
    else:
        main = f"{d:,.1f} km"
    if compact:
        return main
    if cat == "black_hole" and d >= 1e8:
        return f"{main}（{d / AU_KM:,.0f} AU）"
    if d >= DIAM_SUN_MIN_KM:
        return f"{main}（{num3(d / D_SUN_KM)} × 太阳直径）"
    return f"{main}（{num3(d / D_EARTH_KM)} × 地球直径）"


def fmt_lum(w, cat=None, compact=False):
    """光度：主单位 W 科学计数，辅单位 L☉（仅在完整格式）。"""
    if w is None:
        return None
    main = f"{sci(w)} W"
    return main if compact else f"{main}（{num3(w / L_SUN_W)} L☉）"


def fmt_distance(ly):
    """距离自适应单位：<1 万光年用「光年」，<1 亿用「万光年」，更大用「亿光年」。"""
    if ly is None:
        return None
    if ly < 1e4:
        return f"{ly:,.0f} 光年"
    if ly < 1e9:
        return f"{ly / 1e4:,.0f} 万光年"
    return f"{ly / 1e8:,.0f} 亿光年"


def fmt_km(a):
    if a is None:
        return None
    return f"{a:,.0f} km"


def fmt_axis(a, parent):
    if a is None:
        return None
    s = fmt_km(a)
    if parent == "sun":
        s += f"（{a / AU_KM:.3g} AU）"
    return s


def fmt_temp(t, cat=None, compact=False):
    """温度：底层 mean_temp_c 存的是「开尔文 − 273.15」等效摄氏值。

    v1.8 起主单位统一 K（此前恒星/星云显示 K、行星显示 °C，同一字段双口径）；
    有表面温度的固态天体在完整格式下额外括注 ℃，兼顾直观与专业。
    """
    if t is None:
        return None
    k = float(t) + 273.15
    if k >= 1e6:
        main = f"{sci(k)} K"                # 中子星表面：1.6×10⁶ K
    elif k >= 1000:
        main = f"{k:,.0f} K"
    else:
        main = f"{k:.0f} K"
    if compact or cat not in SURFACE_TEMP_CATS:
        return main
    # 统一保留 1 位小数（:g 去掉多余尾零），避免 K→℃ 换算的浮点噪声裸露
    v = round(float(t), 1)
    return f"{main}（{v:g} °C）"


def fmt_period(d):
    if d is None:
        return None
    if d < 2:
        return f"{d:.2f} 天"
    if d < 1000:
        return f"{d:.1f} 天"
    return f"{d / 365.25:.1f} 年（{d:,.0f} 天）"


def fmt_rotation(h):
    if h is None:
        return None
    retro = h < 0
    h = abs(h)
    s = f"{h / 24:.2f} 天" if h >= 48 else f"{h:.2f} 小时"
    return ("逆行自转 · " if retro else "") + s


def fmt_velocity(v):
    if v is None:
        return None
    if v >= 1e5:
        return f"{sci(v)} km/s"             # 中子星逃逸速度：1.93×10⁵ km/s
    return f"{v:.3f} km/s" if v < 1 else f"{v:.2f} km/s"


def fmt_gravity(g):
    if g is None:
        return None
    if g >= 1e4 or g < 0.01:
        return f"{sci(g)} m/s²"             # 白矮星 4.26×10⁶ / 超巨星 2.82×10⁻³
    return f"{g:.2f} m/s²"


def fmt_pressure(p):
    if p is None:
        return None
    if p == 0:
        return "≈ 0（可忽略）"
    if p < 0.001:
        e = math.floor(math.log10(p))
        return f"{p / 10 ** e:.3g}×10{sup(e)} bar"
    return f"{p:g} bar"


def fmt_angle(x):
    return None if x is None else f"{x:.4g}°"


def fmt_ecc(e):
    return None if e is None else f"{e:.4g}"


def fmt_albedo(a):
    return None if a is None else f"{a:.2f}"


def fmt_yn(v):
    return {True: "是", False: "否", None: "未知"}[v]


def dash(v):
    return v if v is not None else "—"


def table_html(rows, en_map=None, head_en=None, row_head_en=None):
    """两列参数表 → 裸 HTML <table> 行列表。

    en_map: {单元格中文原文: 英文译稿}，由调用方按天体 id + 字段从
    docs/data/i18n_fields.json 构造，只做精确整串查找，不做名称归一化。
    head_en: (中文表头, 英文表头) 覆盖默认「参数 / 数值」，供目录页等
    不走 i18n_fields.json 的表使用 data-en 精确翻译。
    row_head_en: {中文行名: 英文行名}，同上，精确匹配。

    空值行（None / "" / "—"）直接不渲染：稀疏天体不再出现整列破折号，
    太阳的轨道表从 7 行缩到实际有值的 2 行。全空时返回空列表，
    调用方据此跳过整个区块（不再输出只有表头的空表）。

    用 HTML 而非 Markdown 表格：可精确控制 DOM 结构，供 .obj-data-grid
    在桌面排成双列；同时长文本里的 "|" 不会破坏表格语法。
    表格不带 class，.md-typeset table 基础样式照常生效。
    """
    kept = [(k, v) for k, v in rows if v is not None and v != "" and v != "—"]
    if not kept:
        return []
    out = ["<table>", "<thead><tr><th%s>参数</th><th%s>数值</th></tr></thead>" % (
        en_attr((head_en or ("", ""))[0]), en_attr((head_en or ("", ""))[1])), "<tbody>"]
    for k, v in kept:
        en = (en_map or {}).get(v) if isinstance(v, str) else None
        k_en = (row_head_en or {}).get(k)
        out.append(f'<tr><th scope="row"{en_attr(k_en)}>{k}</th><td{en_attr(en)}>{v}</td></tr>')
    out += ["</tbody>", "</table>"]
    return out


def load_data(root):
    return json.loads((root / "docs" / "data" / "astro.json").read_text(encoding="utf-8"))


def article_body(root, slug):
    """返回 (内容标题, 正文)；没有则 (None, None)。内容源在仓库根 articles/（docs 外，不单独建页）。
    标题优先取正文 H1，其次 frontmatter 的 title 字段。"""
    p = root / "articles" / f"{slug}.md"
    if not p.exists():
        return None, None
    raw = p.read_text(encoding="utf-8")
    fm_title = None
    fm = re.match(r"\A---\n(.*?)\n---\n", raw, flags=re.S)
    if fm:
        mt = re.search(r"^title:\s*(.+)$", fm.group(1), flags=re.M)
        if mt:
            fm_title = mt.group(1).strip().strip('"').strip("'")
    text = re.sub(r"\A---\n.*?\n---\n", "", raw, flags=re.S).strip()
    m = re.match(r"#\s+(.+)", text)
    title = m.group(1).strip() if m else fm_title
    if m:
        text = text[m.end():].strip()
    return title, text


def img_block(o, base="", show_credit=False):
    """天体图片块。base 为图片相对路径前缀（相对页面 URL，非源文件路径）：
    首页 index.md（URL /）传 ""；详情页 objects/<id>.md（URL /objects/<id>/，
    use_directory_urls 默认开启）需退两级到站根，传 "../../"。
    show_credit=True 时附带影像署名（仅详情页；image_credit/image_url 字段，
    由 scripts/nasa_image.py 登记 NASA 真实影像时写入）。
    影像署名的英文译稿按天体 id 从 i18n_fields.json 精确取，不做文本匹配。
    署名含来源链接时必须用 data-en-html 整块替换：data-en 走 textContent
    赋值，会把 <a> 抹掉，切回中文也无法还原链接。"""
    cat = o["category"]
    img = o.get("image")
    credit_en = fen(o.get("id"), "image_credit") if show_credit else None
    if img:
        inner = (f'<div class="astro-img {cat}">'
                 f'<img src="{base}{img}" alt="{o["name"]}" loading="lazy"></div>')
        if show_credit and o.get("image_credit"):
            credit = o["image_credit"]
            en_credit = credit_en or credit  # 无译稿时安全降级为原文
            if o.get("image_url"):
                href = html_escape(str(o["image_url"]), quote=True)
                credit = (f'<a href="{href}" target="_blank" rel="noopener">{credit}</a>')
                en_credit = (f'<a href="{href}" target="_blank" rel="noopener">{en_credit}</a>')
            en_html = "Image: " + en_credit
            inner += (f'<div class="astro-img-credit"'
                      f' data-en-html="{html_escape(en_html, quote=True)}">'
                      f'影像：{credit}</div>')
            return f'<div class="obj-hero-imgwrap">{inner}</div>'
        return inner
    return (f'<div class="astro-img {cat} astro-img-fallback">'
            f'<span>{o["name"][0]}</span></div>')


def article_entries(root, o):
    """该天体关联的内容 [(slug, title)]。兼容 article（单个 slug）与 articles（数组）两种字段。"""
    slugs = []
    if o.get("article"):
        slugs.append(o["article"])
    for a in o.get("articles") or []:
        slug = a["slug"] if isinstance(a, dict) else a
        if slug not in slugs:
            slugs.append(slug)
    entries = []
    for slug in slugs:
        title, _ = article_body(root, slug)
        entries.append((slug, title or slug))
    return entries


def _estimate_values(s):
    """从 estimate 块读出统一单位（km / kg / ℃ / W）的估算值。

    卡片的 data-* 与展示一律用 km / kg / ℃（与精档 astro.json 同口径），
    否则 R☉/M☉ 与 km/kg 混在 data-radius 里做排序会把估算星全排到最后。
    新字段由 estimate_stellar.py 产出；旧数据兜底按常数换算。
    """
    est = s.get("estimate") or {}
    r = (est.get("radius_sun") or {}).get("value")
    m = (est.get("mass_sun") or {}).get("value")
    t = (est.get("temp_k") or {}).get("value")
    r_km = (est.get("radius_sun") or {}).get("radius_km")
    if r_km is None and r is not None:
        r_km = r * R_SUN_KM
    m_kg = (est.get("mass_sun") or {}).get("mass_kg")
    if m_kg is None and m is not None:
        m_kg = m * M_SUN_KG
    t_c = (est.get("temp_k") or {}).get("temp_c")
    if t_c is None and t is not None:
        t_c = t - 273.15
    lum_val = (est.get("lum_bol_sun") or {}).get("value")
    if lum_val is None:
        lum_val = s.get("lum")
    lum_w = lum_val * L_SUN_W if lum_val is not None else None
    return est, r_km, m_kg, t_c, lum_w


def _bright_card(o, dedup_ids):
    """目录级亮星的总览卡片（估算值带醒目标注）。返回 (meta, html) 或 None。"""
    if o["id"] in dedup_ids:
        return None  # 精档已有该天体，以精档为准
    s = o
    est, r_km, m_kg, t_c, _ = _estimate_values(s)
    name, name_en, con_line, con_en_line = bright_names(s)
    cls = SC.class_of_bright(s)
    cls_zh, cls_en = SC.names(cls)
    # 卡片只展示质量 + 直径两项；温度/光度等估算保留在弹窗内
    stats = []
    mass_s = fmt_mass(m_kg, "star", True)
    if mass_s:
        stats.append(f'<span title="估算：主序质量">≈{mass_s}</span>')
    diam_s = fmt_diameter(r_km, "star", True)
    if diam_s:
        stats.append(f'<span title="估算：斯特藩-玻尔兹曼反推">≈{diam_s}</span>')
    stats_html = f'        <div class="astro-card-stats">{"".join(stats)}</div>' if stats else ''
    photo_cls, photo_style = card_photo_attrs(s["id"], "star", "cosmic")
    name_full = f'{name} {name_en}'
    con, xiu, ast = sky_of_star(s)
    L = [
        f'  <article class="astro-card astro-card--estimated{card_sky_class(s["id"], cls)}{photo_cls}"{photo_style} data-id="{s["id"]}" data-category="{cls}"'
        f' data-constellation="{con or ""}" data-xiu="{xiu or ""}" data-xingguan="{ast or ""}"'
        f' data-name="{html_escape(name, quote=True)} {html_escape(name_en, quote=True)}"'
        f' data-mass="{m_kg if m_kg is not None else ""}"'
        f' data-radius="{r_km if r_km is not None else ""}"'
        f' data-density=""'
        f' data-temp="{t_c if t_c is not None else ""}"'
        f' data-period="" data-moons="">',
        f'    <a class="astro-card-link" href="?object={s["id"]}">',
        f'      <div class="astro-img star"><img src="{ai_star_tex(s["id"], s["tex"], s.get("mag"))}" alt="{html_escape(name, quote=True)}" loading="lazy"></div>',
        '      <div class="astro-card-body">',
        f'        <div class="astro-card-title"><span data-en="{html_escape(name_en, quote=True)}">'
        f'{html_escape(name)}</span> '
        f'<span class="est-flag" title="物理量均为估算值" data-en="est.">估算</span></div>',
        f'        <p class="astro-card-tagline" data-en="{html_escape(con_en_line + " · HIP " + str(s["hip"]), quote=True)}">'
        f'{html_escape(con_line)} · HIP {s["hip"]}</p>',
        stats_html,
        '      </div>',
        f'      <span class="astro-badge {cls}" data-en="{html_escape(cls_en, quote=True)}">{cls_zh}</span>',
        '    </a>',
        '  </article>',
    ]
    return ({
        "id": s["id"], "cat": cls, "con": con, "xiu": xiu, "xingguan": ast, "name": name_full,
        "mass": m_kg, "radius": r_km, "density": None,
        "temp": t_c, "period": None, "moons": None,
    }, "\n".join(L))


def _catalog_card(s):
    """目录级肉眼星（HYG 全表减去已有名字/精档）：与亮星同口径的估算值。

    v2.11 起全表统一推算：data-mass / data-radius 填 km / kg 估算值，
    与精档、亮星一起参与排序与对比；极少数缺少推算条件的星回退显示星等/距离。
    """
    est, r_km, m_kg, t_c, _ = _estimate_values(s)
    name, name_en, con_line, con_en_line = bright_names(s)
    cls = SC.class_of_bright(s)
    cls_zh, cls_en = SC.names(cls)
    mag = s.get("mag")
    dist = s.get("dist_ly")
    tag_zh = con_line
    tag_en = con_en_line
    stats = []
    mass_s = fmt_mass(m_kg, "star", True)
    if mass_s:
        stats.append(f'<span title="估算：主序质量">≈{mass_s}</span>')
    diam_s = fmt_diameter(r_km, "star", True)
    if diam_s:
        stats.append(f'<span title="估算：斯特藩-玻尔兹曼反推">≈{diam_s}</span>')
    if not stats:
        if mag is not None:
            stats.append(f'<span title="Apparent magnitude">mag {mag:g}</span>')
        if dist is not None:
            stats.append(f'<span data-en="{dist:g} light-years" title="Distance">{dist:g} 光年</span>')
    stats_html = f'        <div class="astro-card-stats">{"".join(stats)}</div>' if stats else ''
    est_flag = (' <span class="est-flag" title="物理量均为估算值" data-en="est.">估算</span>'
                if (r_km is not None or m_kg is not None) else '')
    est_cls = " astro-card--estimated" if est_flag else ""
    con, xiu, ast = sky_of_star(s)
    L = [
        f'  <article class="astro-card astro-card--catalog{est_cls}{card_sky_class(s["id"], cls)}" data-id="{s["id"]}" data-category="{cls}"'
        f' data-constellation="{con or ""}" data-xiu="{xiu or ""}" data-xingguan="{ast or ""}"'
        f' data-name="{html_escape(name, quote=True)} {html_escape(name_en, quote=True)}"'
        f' data-mass="{m_kg if m_kg is not None else ""}"'
        f' data-radius="{r_km if r_km is not None else ""}"'
        f' data-density=""'
        f' data-temp="{t_c if t_c is not None else ""}"'
        f' data-period="" data-moons="">',
        f'    <a class="astro-card-link" href="?object={s["id"]}">',
        f'      <div class="astro-img star"><img src="{ai_star_tex(s["id"], s["tex"], s.get("mag"))}" alt="{html_escape(name, quote=True)}" loading="lazy"></div>',
        '      <div class="astro-card-body">',
        f'        <div class="astro-card-title"><span data-en="{html_escape(name_en, quote=True)}">'
        f'{html_escape(name)}</span>{est_flag}</div>',
        f'        <p class="astro-card-tagline" data-en="{html_escape(tag_en, quote=True)}">'
        f'{html_escape(tag_zh)}</p>',
        stats_html,
        '      </div>',
        f'      <span class="astro-badge {cls}" data-en="{html_escape(cls_en, quote=True)}">{cls_zh}</span>',
        '    </a>',
        '  </article>',
    ]
    return ({
        "id": s["id"], "cat": cls, "con": con, "xiu": xiu, "xingguan": ast, "name": f"{name} {name_en}",
        "mass": m_kg, "radius": r_km, "density": None,
        "temp": t_c, "period": None, "moons": None,
    }, "\n".join(L))


def _object_card(o):
    """精档天体的总览卡片。返回 (meta, html)。"""
    ph, orb = o.get("physical") or {}, o.get("orbit") or {}
    m, r = ph.get("mass_kg"), ph.get("radius_km")
    cat = o["category"]
    # 卡片只展示质量 + 直径两项，保证全站卡片高度一致；温度/光度/密度等详见弹窗
    stats = [s for s in (fmt_mass(m, cat, True), fmt_diameter(r, cat, True)) if s]
    stats_html = "".join(f"<span>{s}</span>" for s in stats)
    cls = SC.class_of_object(o)
    cls_zh, cls_en = SC.names(cls)
    con, xiu, ast = sky_of_object(o)
    sky_cls = card_sky_class(o["id"], cls)
    photo_cls, photo_style = card_photo_attrs(o["id"], cat, o.get("image_source"))
    dens = ph.get("density_g_cm3")
    temp = ph.get("mean_temp_c")
    period = orb.get("orbital_period_days")
    moons = (o.get("moons") or {}).get("count")
    L = [
        f'  <article class="astro-card{sky_cls}{photo_cls}"{photo_style} data-id="{o["id"]}" data-category="{cls}"'
        f' data-constellation="{con or ""}" data-xiu="{xiu or ""}" data-xingguan="{ast or ""}"'
        f' data-name="{o["name"]} {o["name_en"]}"'
        f' data-mass="{m if m is not None else ""}"'
        f' data-radius="{r if r is not None else ""}"'
        f' data-density="{dens if dens is not None else ""}"'
        f' data-temp="{temp if temp is not None else ""}"'
        f' data-period="{period if period is not None else ""}"'
        f' data-moons="{moons if moons is not None else ""}">',
        f'    <a class="astro-card-link" href="?object={o["id"]}">',
        f'      {img_block(o)}',
        '      <div class="astro-card-body">',
        f'        <div class="astro-card-title">{o["name"]}</div>',
        f'        <p class="astro-card-tagline">{o["tagline"]}</p>',
        f'        <div class="astro-card-stats">{stats_html}</div>',
        '      </div>',
        f'      <span class="astro-badge {cls}" data-en="{html_escape(cls_en, quote=True)}">{cls_zh}</span>',
        '    </a>',
        '  </article>',
    ]
    return ({
        "id": o["id"], "cat": cls, "con": con, "xiu": xiu, "xingguan": ast,
        "name": f'{o["name"]} {o["name_en"]}',
        "mass": m, "radius": r, "density": dens,
        "temp": temp, "period": period, "moons": moons,
    }, "\n".join(L))


def build_cards(data, bright=None, dedup_ids=None, hyg=None):
    """生成全量总览卡片（排序元数据 + HTML 片段），供首屏与 cards.json 共用。"""
    dedup_ids = dedup_ids or set()
    cards = [_object_card(o) for o in data["objects"]]
    if bright:
        for s in bright["stars"]:
            rec = _bright_card(s, dedup_ids)
            if rec is not None:
                cards.append(rec)
    if hyg:
        bright_ids = {s["id"] for s in (bright or {}).get("stars", [])}
        for s in hyg["stars"]:
            if s["id"] in bright_ids or s["id"] in dedup_ids:
                continue
            cards.append(_catalog_card(s))
    return cards


def build_index(data, bright=None, dedup_ids=None, cards=None, hyg=None):
    objs = data["objects"]
    dedup_ids = dedup_ids or set()
    n = len(objs) + (len(hyg["stars"]) if hyg else 0) - len(dedup_ids) if hyg else \
        len(objs) + (len(bright["stars"]) if bright else 0) - len(dedup_ids)
    cats = {}
    for o in objs:
        c = SC.class_of_object(o)
        cats[c] = cats.get(c, 0) + 1
    for s in (hyg or bright or {}).get("stars", []):
        if s["id"] in dedup_ids:
            continue
        c = SC.class_of_bright(s)
        cats[c] = cats.get(c, 0) + 1
    if cards is None:
        cards = build_cards(data, bright, dedup_ids, hyg)
    # 星座 / 古天区 / 星官计数从卡片元数据直接汇总，保证下拉与 cards.json 严格一致
    con_counts, xiu_counts, ast_counts = {}, {}, {}
    for meta, _ in cards:
        ck = meta.get("con") or "__none__"
        xk = meta.get("xiu") or "__none__"
        ak = meta.get("xingguan") or "__none__"
        con_counts[ck] = con_counts.get(ck, 0) + 1
        xiu_counts[xk] = xiu_counts.get(xk, 0) + 1
        ast_counts[ak] = ast_counts.get(ak, 0) + 1
    # 首屏只预渲染默认排序（直径 ↓）第一页，其余卡片由 cards.json 索引 + 分片按需注入
    first = sorted(cards, key=lambda c: (c[0]["radius"] is None,
                                         -(c[0]["radius"] if c[0]["radius"] is not None else 0)))[:PAGE_SIZE]
    L = []
    L.append("---")
    L.append('description: "收录 %d 个天体的结构化数据：质量、直径、密度、表面温度、'
             '轨道周期与卫星数量，以及 HYG 肉眼亮星全表（含推算参数与依据）；支持按分类、星座、中国古天区（三垣+二十八宿）、星官筛选、按数值排序、分页浏览。"' % n)
    L.append("---")
    L.append("")
    L.append('<div class="astro-toolbar">')
    L.append('  <label class="astro-pick">')
    L.append('    <span class="astro-pick-label" data-en="Category">分类</span>')
    L.append('    <select id="astro-cat" class="astro-select" aria-label="按分类筛选">')
    L.append(f'      <option value="all" data-count="{n}">全部 {n}</option>')
    for key in CAT_ORDER:
        if cats.get(key):
            L.append(f'      <option value="{key}" data-count="{cats[key]}">{CAT_ZH[key]} {cats[key]}</option>')
    L.append("    </select>")
    L.append("  </label>")
    L.append('  <label class="astro-pick">')
    L.append('    <span class="astro-pick-label" data-en="Constellation">星座</span>')
    L.append('    <select id="astro-con" class="astro-select" aria-label="按星座筛选">')
    L.append(f'      <option value="all" data-count="{n}">全部 {n}</option>')
    for c in CON_CONSTS.values():
        k, cnt = c["abbr"], con_counts.get(c["abbr"], 0)
        if cnt:
            L.append(f'      <option value="{k}" data-count="{cnt}">{c["zh"]} {cnt}</option>')
    if con_counts.get("__none__"):
        L.append(f'      <option value="__none__" data-count="{con_counts["__none__"]}">'
                 f'无归属 {con_counts["__none__"]}</option>')
    L.append("    </select>")
    L.append("  </label>")
    L.append('  <label class="astro-pick">')
    L.append('    <span class="astro-pick-label" data-en="Chinese Region">古天区</span>')
    L.append('    <select id="astro-xiu" class="astro-select" aria-label="按中国古天区筛选">')
    L.append(f'      <option value="all" data-count="{n}">全部 {n}</option>')
    for r in XIU_ROWS:
        cnt = xiu_counts.get(r["key"], 0)
        if cnt:
            L.append(f'      <option value="{r["key"]}" data-count="{cnt}">{r["zh"]} {cnt}</option>')
    if xiu_counts.get("__none__"):
        L.append(f'      <option value="__none__" data-count="{xiu_counts["__none__"]}">'
                 f'无归属 {xiu_counts["__none__"]}</option>')
    L.append("    </select>")
    L.append("  </label>")
    L.append('  <label class="astro-pick">')
    L.append('    <span class="astro-pick-label" data-en="Chinese Asterism">星官</span>')
    L.append('    <select id="astro-xingguan" class="astro-select" aria-label="按中国星官筛选">')
    L.append(f'      <option value="all" data-count="{n}">全部 {n}</option>')
    _reg_zh = {r["key"]: r["zh"] for r in XIU_ROWS}
    _reg_order = {r["key"]: r["order"] for r in XIU_ROWS}
    for a in sorted(ASTERISMS, key=lambda x: (_reg_order.get(x["region"], 99), x["display"])):
        cnt = ast_counts.get(a["id"], 0)
        if cnt:
            reg = _reg_zh.get(a["region"], "近南极")
            L.append(f'      <option value="{a["id"]}" data-count="{cnt}">'
                     f'{html_escape(reg)} · {html_escape(a["display"])} {cnt}</option>')
    if ast_counts.get("__none__"):
        L.append(f'      <option value="__none__" data-count="{ast_counts["__none__"]}">'
                 f'无归属 {ast_counts["__none__"]}</option>')
    L.append("    </select>")
    L.append("  </label>")
    L.append('  <label class="astro-pick">')
    L.append('    <span class="astro-pick-label" data-en="Sort">排序</span>')
    L.append('    <select id="astro-sort" class="astro-select" aria-label="排序方式">')
    L.append('      <option value="name">名称</option>')
    L.append('      <option value="mass">质量 ↓</option>')
    L.append('      <option value="radius" selected>直径 ↓</option>')
    L.append('      <option value="density">密度 ↓</option>')
    L.append('      <option value="temp">表面温度 ↓</option>')
    L.append('      <option value="period">轨道周期 ↓</option>')
    L.append('      <option value="moons">卫星数量 ↓</option>')
    L.append("    </select>")
    L.append("  </label>")
    L.append("</div>")
    L.append('<p class="astro-count" id="astro-count"></p>')
    L.append("")
    L.append('<div class="astro-grid">')
    for _, html in first:
        L.append(html)
    L.append("</div>")
    L.append('<p class="astro-empty" id="astro-empty" hidden'
             ' data-en="No matching objects. Try another filter.">没有匹配的天体，换个条件试试。</p>')
    L.append('<nav class="astro-pager" id="astro-pager" aria-label="分页导航" hidden></nav>')
    L.append("")
    meta = data["meta"]
    L.append('<section class="astro-note">')
    L.append("  <h2>数据说明</h2>")
    note_en = (f'Values compiled from NASA / JPL / HYG v3.7 public astronomical sources. '
               f'Each page lists its source and verification date (last: {meta["updated"]}). '
               f'Parameters marked "estimated" (including all HYG catalogue stars) are derived from '
               f'spectral type / luminosity / colour index via physical formulas, not direct measurement '
               f'— open a card for the method. Stars without a derivable radius are excluded from the '
               f'size comparison tool. '
               f'Found an error? Report via <a href="{REPO_URL}/issues" target="_blank" rel="noopener">GitHub Issues</a>.')
    L.append(f'  <p data-en-html="{html_escape(note_en, quote=True)}">'
             f'数值整理自 NASA / JPL / HYG v3.7 等公开天文资料，每个页面均标注来源与核对日期（最近核对：{meta["updated"]}）。'
             f'标有「估算」的恒星参数（含 HYG 全表目录星）由光谱型 / 光度 / 色指数按物理公式推算，非直接测量；点开卡片可查看推算依据。'
             f'极少数缺少推算条件的星不入「天体对比」。'
             f'发现数据错误？欢迎到 <a href="{REPO_URL}/issues">GitHub Issues</a> 反馈。</p>')
    L.append("</section>")
    L.append("")
    illustrated = sum(1 for o in data_objs if o.get("image"))
    L.append(f'<p class="obj-version" data-en="Data version v{VERSION} · {n} objects (estimates labelled)">'
             f'数据版本 v{VERSION} · 收录 {n} 个天体（{illustrated} 精档配图 · 估算值已标注）</p>')
    L.append("")
    return "\n".join(L)


def _star_compare_rows(stars, seen, img_prefix="../"):
    """把带 estimate 的目录星（亮星 / 肉眼星全表）转为对比库条目。"""
    rows = []
    for s in stars:
        if s["id"] in seen:
            continue
        _, radius_km, mass_kg, temp_c, lum_w = _estimate_values(s)
        if radius_km is None:
            continue
        seen.add(s["id"])
        name, name_en, _, _ = bright_names(s)
        cls = SC.class_of_bright(s)
        rows.append({
            "id": s["id"], "name": name, "en": name_en,
            "cat": CAT_ZH[cls], "cat_key": cls, "color": SC.color(cls),
            "estimated": True,
            "mass": mass_kg, "radius": radius_km,
            "density": None, "gravity": None, "escape": None,
            "temp": temp_c, "lum": lum_w, "distance": s.get("dist_ly"),
            "rotation": None, "subtype": CAT_ZH[cls],
            "rings": False,
            "image": f"{img_prefix}{ai_star_tex(s['id'], s.get('tex'), s.get('mag'))}",
            "ext": False,
            "diameter_text": fmt_diameter(radius_km, "star", True),
            "mass_text": fmt_mass(mass_kg, "star", True),
            "temp_text": fmt_temp(temp_c, "star", True),
            "lum_text": fmt_lum(lum_w, "star", True),
        })
    return rows


def sizecompare_payload(objs, bright=None, dedup_ids=None, hyg=None, img_prefix="../"):
    """天体对比页精简数据（含相对图片路径，供前端按真实比例绘制球体）。

    仅收录有半径（体积）数据的对象，避免新增天体缺少尺寸时在下拉列表里造成困扰。
    目录星估算半径/质量统一为 km / kg 与精档同口径；缺失的密度、重力、逃逸速度留空
    （估算未覆盖），前端显示「—」而不是编造。v2.11 起全表 HYG 均参与对比。
    """
    rows = []
    dedup_ids = dedup_ids or set()
    seen = set(dedup_ids)
    for o in objs:
        ph, orb = o.get("physical") or {}, o.get("orbit") or {}
        if ph.get("radius_km") is None:
            continue
        img = o.get("image")
        r = o.get("rings")
        cls = SC.class_of_object(o)
        rows.append({
            "id": o["id"], "name": o["name"], "en": o["name_en"],
            "cat": CAT_ZH[cls], "cat_key": cls, "color": SC.color(cls),
            "estimated": False,
            "mass": ph.get("mass_kg"), "radius": ph.get("radius_km"),
            "density": ph.get("density_g_cm3"), "gravity": ph.get("gravity_m_s2"),
            "escape": ph.get("escape_velocity_km_s"), "temp": ph.get("mean_temp_c"),
            "lum": o.get("luminosity_w"), "distance": o.get("distance_ly"),
            "rotation": orb.get("rotation_period_hours"),
            "subtype": o.get("subtype"),
            "rings": bool(r) if r is not None else False,
            "image": (img_prefix + img) if img else None,
            # 延展天体（星云/星系/星团/大尺度结构）：贴图全幅≈天体本身，
            # 对比页按「全幅=等效球径」绘制（非真实形状，示意），跳过球体测量
            "ext": o["category"] in EXT_CATS,
            # v1.8 起：单位字符串由生成器统一产出（全站唯一实现），compare.js
            # 直接读这些字段，不再自带第二套 fmtRadius/fmtMassCat/fmtTemp/fmtLum。
            # 半径仍按原值传给可视化（半径比 = 直径比，缩放计算不受影响）。
            "diameter_text": fmt_diameter(ph.get("radius_km"), o["category"]),
            "mass_text": fmt_mass(ph.get("mass_kg"), o["category"]),
            "temp_text": fmt_temp(ph.get("mean_temp_c"), o["category"]),
            "lum_text": fmt_lum(o.get("luminosity_w"), o["category"]),
        })
    if bright:
        rows.extend(_star_compare_rows(bright["stars"], seen, img_prefix))
    if hyg:
        rows.extend(_star_compare_rows(hyg["stars"], seen, img_prefix))
    return json.dumps({"rows": rows}, ensure_ascii=False, separators=(",", ":"))


def build_compare(data, n):
    """docs/compare.md — 天体对比工具页：两个天体选择框 + 按真实直径比例绘制球体 +
    体积/质量等直观倍数数据。纯前端渲染，对比数据由 data/sizecompare.json 懒加载。
    仅收录有体积（半径）数据的精档与目录星，缺失尺寸者不入对比库。"""
    L = []
    L.append("---")
    L.append('description: "选择任意两个天体，按真实直径比例直观对比大小、体积与质量，支持一键交换与分享链接。"')
    L.append("---")
    L.append("")
    L.append("# 天体对比")
    L.append("")
    en_intro = (f"Pick any two objects (filterable by type); below, spheres are drawn to true diameter scale, "
               f"listing intuitive multiples of volume, mass and other key data. When sizes differ vastly, "
               f"the smaller one is scaled to a dot (with actual ratio noted), avoiding distortion; "
               f"all {n} objects with known size can be compared.")
    zh_intro = (f"选择任意两个天体（可按类型筛选），下方会按<strong>真实直径比例</strong>绘制它们的球体，"
               f"并列出体积、质量等关键数据的直观倍数。尺寸悬殊时较小的一方会按比例缩为<strong>一个点</strong>"
               f"（附实际倍数说明），不再失真放大；已有体积数据的 {n} 个天体均可参与对比。"
               f"标有「估算」的恒星，其半径 / 质量 / 温度由光谱型与光度推算，非直接测量。")
    en_intro += " Parameters marked 'est.' are inferred from spectral type and luminosity, not measured."
    L.append(f'<p data-en="{en_intro}">{zh_intro}</p>')
    L.append("")
    L.append('<div class="sizecmp-bar">')
    L.append('  <div class="sizecmp-pick">')
    L.append('    <span class="sizecmp-label">天体 A</span>')
    L.append('    <select id="sizecmp-cat-a" class="sizecmp-select sizecmp-cat" aria-label="筛选天体 A 的类型"></select>')
    L.append('    <select id="sizecmp-a" class="sizecmp-select" aria-label="选择天体 A"></select>')
    L.append("  </div>")
    L.append('  <div class="sizecmp-pick">')
    L.append('    <span class="sizecmp-label">天体 B</span>')
    L.append('    <select id="sizecmp-cat-b" class="sizecmp-select sizecmp-cat" aria-label="筛选天体 B 的类型"></select>')
    L.append('    <select id="sizecmp-b" class="sizecmp-select" aria-label="选择天体 B"></select>')
    L.append("  </div>")
    L.append("</div>")
    L.append("")
    L.append('<div class="sizecmp-viz">')
    L.append('  <div id="sizecmp-viz-canvas" class="sizecmp-viz-canvas"></div>')
    L.append('  <p class="sizecmp-viz-note" id="sizecmp-viz-note"></p>')
    L.append("</div>")
    L.append("")
    L.append("<h2>详细数据对比</h2>")
    L.append('<div class="sizecmp-detail" id="sizecmp-detail"></div>')
    L.append("")
    L.append("<h2>核心倍数</h2>")
    L.append('<div class="sizecmp-ratios" id="sizecmp-ratios"></div>')
    L.append("")
    L.append('<p class="sizecmp-share" id="sizecmp-share"></p>')
    L.append("")
    return "\n".join(L)


# ---- 3D 可视化覆盖契约（P3：viz-manifest.json）----
# 主站与 3D 仓库解耦：哪些天体有 3D 模型、去哪个外链，全在 viz-manifest.json。
# 缺失条目 = 该天体无 3D 覆盖 → 详情页不渲染 3D 块（优雅降级）。
VIZ_MANIFEST = {}
VIZ_REPO_NAME = {"solar-3d": "astro-solar-3d"}


def load_viz_manifest(root):
    p = root / "viz-manifest.json"
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8")).get("objects", {})
    except Exception:
        return {}


def viz_block(oid):
    """详情页 3D 嵌入块：复用 .solar-embed 组件（全屏/铺满/源切换由 solar-embed.js 处理）。

    无覆盖 → 返回空字符串（不渲染）。多来源 → 渲染来源切换按钮，默认嵌入第一个。
    """
    entries = VIZ_MANIFEST.get(oid)
    if not entries:
        return ""
    primary = entries[0]
    src_btns = ""
    if len(entries) > 1:
        btns = "".join(
            f'<button type="button" class="solar-src-btn" data-src="{e["src"]}">{e["title"]}</button>'
            for e in entries)
        src_btns = btns
    repos = "、".join(VIZ_REPO_NAME.get(e["repo"], e["repo"]) for e in entries)
    title_attr = primary.get("name") or primary["title"]
    full = primary.get("full", primary["src"])
    return (
        '<div class="solar-embed obj-viz">\n'
        '  <div class="solar-bar">\n'
        '    <span class="solar-title">3D 交互可视化</span>\n'
        f'    <span class="solar-bar-btns">{src_btns}</span>\n'
        '  </div>\n'
        '  <div class="solar-frame">\n'
        f'    <iframe src="{primary["src"]}" title="{title_attr} 三维模型" '
        'loading="lazy" allowfullscreen allow="fullscreen"></iframe>\n'
        '  </div>\n'
        f'  <p class="obj-viz-note">由外部 3D 项目（{repos}）提供，与本站数据独立维护；'
        f'嵌入为精简界面，<a href="{full}" target="_blank" rel="noopener">打开完整交互版 ↗</a>。</p>\n'
        '</div>'
    )


def build_object(root, o, by_id, order, registry=None):
    oid = o["id"]
    ph, orb = o.get("physical") or {}, o.get("orbit") or {}
    cat = o["category"]
    # 数据层自由文本译稿：按 id + 字段取出，再以「中文原文」为精确键供表格渲染。
    # 源文案改动后这里查不到 → 单元保持中文，由 i18n.js 漂移检测暴露。
    fmap = FIELD_EN.get("objects", {}).get(oid, {})
    en_map = {}
    for f in ("subtype", "note", "atmosphere", "spectral_type", "constellation",
              "image_credit", "members", "host_star"):
        v = o.get(f)
        if isinstance(v, str) and v and fmap.get(f):
            en_map[v] = fmap[f]
    L = []
    L.append("---")
    # SEO description 用 compact 格式控制长度，且必须给「直径」口径（v1.8 起）
    desc_mass = dash(fmt_mass(ph.get("mass_kg"), cat, True))
    desc_diameter = dash(fmt_diameter(ph.get("radius_km"), cat, True))
    size_lbl = size_label(cat)
    if cat in STAR_LIKE or cat == "galaxy":
        desc_extra = f'光度 {dash(fmt_lum(o.get("luminosity_w"), cat, True))}'
    elif cat == "black_hole" or cat in EXT_CATS:
        desc_extra = f'距离 {dash(fmt_distance(o.get("distance_ly")))}'
    else:
        desc_extra = f'密度 {dash(f"{ph["density_g_cm3"]:g} g/cm³" if ph.get("density_g_cm3") else None)}'
    L.append(f'description: "{o["name"]}（{o["name_en"]}）的天体数据：{desc_mass}、'
             f'{size_lbl} {desc_diameter}、{desc_extra}、'
             f'温度 {dash(fmt_temp(ph.get("mean_temp_c"), cat, True))}。数据整理自公开天文资料。"')
    # 详情页去掉右侧 TOC 栏：正文列从 ~764px 放宽到 ~1006px（1440 视口），
    # 给双列参数表与后续 3D 嵌入腾出宽度；页面短、标题少，TOC 价值低于宽度
    L.append("hide:")
    L.append("  - toc")
    L.append("---")
    L.append("")
    sky_cls = card_sky_class(o["id"], cat)
    photo_cls, photo_style = card_photo_attrs(o["id"], cat, o.get("image_source"), hero=True)
    L.append(f'<div class="obj-hero{sky_cls}{photo_cls}"{photo_style}>')
    L.append(f'  {img_block(o, "../../", show_credit=True)}')
    L.append('  <div class="obj-hero-info">')
    L.append(f'    <span class="astro-badge {cat}">{CAT_ZH[cat]}</span>')
    L.append(f'    <h1>{o["name"]} <small>{o["name_en"]}</small></h1>')
    L.append(f'    <p class="obj-tagline" data-obj-id="{o["id"]}">{o["tagline"]}</p>')
    # 速览摘要：只留 2 个最具辨识度的量，压成单行（compact 保证移动端不折成多行）。
    # 完整带辅单位的明细统一放在下面的「物理参数」表，避免同屏重复。
    summary = []
    size = fmt_diameter(ph.get("radius_km"), cat, True)
    mass = fmt_mass(ph.get("mass_kg"), cat, True)
    if size:
        summary.append(f"{size_lbl} {size}")
    if mass:
        summary.append(f"质量 {mass}")
    if summary:
        L.append(f'    <p class="obj-summary">{" · ".join(summary)}</p>')
    L.append("  </div>")
    L.append("</div>")
    L.append("")
    parent = by_id.get(o.get("parent"))
    if parent:
        L.append(f'<p class="obj-parent">母天体：<a href="../{parent["id"]}/">{parent["name"]}</a>'
                 f' · 分类：{CAT_ZH[cat]}</p>')
    else:
        L.append(f'<p class="obj-parent">分类：{CAT_ZH[cat]}</p>')
    if cat in ("star", "star_system"):
        abbr, reg, ast_id = sky_of_object(o)
        if abbr or reg or ast_id:
            con_en = CON_CONSTS[abbr]["en"] if abbr else (o.get("name_en") or "")
            con_zh = o.get("constellation") or (CON_CONSTS[abbr]["zh"] if abbr else "")
            L.extend(sky_intro_block(abbr, reg, ast_id, con_zh, con_en,
                                     o.get("name"), o.get("name_en")))

    def albedo_text():
        # 主值即展示值；Bond 口径等变体保留在 physical.variants 备查，不再平铺
        return fmt_albedo(ph.get("albedo"))

    if cat == "black_hole":
        # 黑洞：实心球参数（密度/重力/逃逸/气压/反照率）均无意义，只列口径清晰的量
        phys_rows = [
            ("质量", fmt_mass(ph.get("mass_kg"), cat)),
            ("事件视界直径", fmt_diameter(ph.get("radius_km"), cat)),
            ("距离", fmt_distance(o.get("distance_ly"))),
        ]
    elif cat in ("asteroid", "comet"):
        # 小天体：实心球参数大多不适用（彗星是脏雪球、形状不规则），只列有意义的量
        phys_rows = [
            ("质量", fmt_mass(ph.get("mass_kg"), cat)),
            ("平均直径", fmt_diameter(ph.get("radius_km"), cat)),
            *([("平均密度", f"{ph['density_g_cm3']:g} g/cm³")]
              if ph.get("density_g_cm3") else []),
            ("反照率", albedo_text()),
        ]
    elif cat in EXT_CATS:
        phys_rows = [
            ("质量", fmt_mass(ph.get("mass_kg"), cat)),
            ("直径（等效球径）", fmt_diameter(ph.get("radius_km"), cat)),
            *([("光度", fmt_lum(o.get("luminosity_w"), cat))] if o.get("luminosity_w") else []),
            *([("平均温度", fmt_temp(ph.get("mean_temp_c"), cat))]
              if ph.get("mean_temp_c") is not None else []),
            ("距离", fmt_distance(o.get("distance_ly"))),
            *([("类型", o["subtype"])] if o.get("subtype") else []),
        ]
    else:
        phys_rows = [
            ("质量", fmt_mass(ph.get("mass_kg"), cat)),
            ("平均直径", fmt_diameter(ph.get("radius_km"), cat)),
            *([("平均密度", f"{ph['density_g_cm3']:g} g/cm³")]
              if ph.get("density_g_cm3") and cat in DENSITY_CATS else []),
            ("表面重力", fmt_gravity(ph.get("gravity_m_s2"))),
            ("逃逸速度", fmt_velocity(ph.get("escape_velocity_km_s"))),
            ("平均表面温度", fmt_temp(ph.get("mean_temp_c"), cat)),
            ("表面气压", fmt_pressure(ph.get("surface_pressure_bar"))),
            ("反照率", albedo_text()),
        ]
    if o.get("spectral_type"):
        phys_rows.append(("光谱型", o["spectral_type"]))
    if cat in STAR_LIKE and o.get("subtype"):
        phys_rows.append(("恒星类型", o["subtype"]))
    if cat in STAR_LIKE and o.get("luminosity_w"):
        phys_rows.append(("光度", fmt_lum(o["luminosity_w"], cat)))
    if o.get("distance_ly") is not None and cat in STAR_LIKE:
        phys_rows.append(("距离", fmt_distance(o["distance_ly"])))
    if o.get("constellation"):
        phys_rows.append(("星座", o["constellation"]))
    _, reg, ast_id = sky_of_object(o)
    if reg and reg in XIU_META:
        reg_zh = XIU_META[reg]["zh"]
        phys_rows.append(("古天区", reg_zh))
        en_map[reg_zh] = XIU_META[reg]["en"]
    if ast_id and ast_id in AST_META:
        ast_zh = AST_META[ast_id]["display"]
        phys_rows.append(("星官", ast_zh))
        en_map[ast_zh] = AST_META[ast_id]["en"] or ast_zh

    # P0 分层：核心参数（多大/多重/多远/是什么）直显，专业参数折叠。
    # 仅按行名把同一份 phys_rows 拆成两组渲染，数据零改动；行名即本函数既有中文标签。
    CORE_LABELS = {"质量", "平均直径", "直径（等效球径）", "事件视界直径", "距离",
                   "类型", "恒星类型", "星座", "古天区", "星官"}
    core_rows = [(k, v) for k, v in phys_rows if k in CORE_LABELS]
    adv_rows = [(k, v) for k, v in phys_rows if k not in CORE_LABELS]
    SKY_ROW_EN = {"古天区": "Chinese Region", "星官": "Chinese Asterism"}

    blocks = []
    if core_rows:
        t = table_html(core_rows, en_map, row_head_en=SKY_ROW_EN)
        if t:
            blocks.append(("物理参数", "physical", t))
    if adv_rows:
        t = table_html(adv_rows, en_map)
        if t:
            blocks.append(("进阶参数", "advanced", t, True))

    orows = [
        ("半长轴", fmt_axis(orb.get("semimajor_axis_km"), o.get("parent"))),
        ("轨道周期", fmt_period(orb.get("orbital_period_days"))),
        ("平均轨道速度", fmt_velocity(orb.get("orbital_velocity_km_s"))),
        ("轨道倾角", fmt_angle(orb.get("inclination_deg"))),
        ("轨道偏心率", fmt_ecc(orb.get("eccentricity"))),
        ("转轴倾角", fmt_angle(orb.get("obliquity_deg"))),
        ("自转周期", fmt_rotation(orb.get("rotation_period_hours"))),
    ]
    t = table_html(orows, en_map)
    if t:
        blocks.append(("轨道参数", "orbit", t))

    feat_rows = []
    if cat in EXT_CATS or cat == "black_hole":
        # 延展天体/黑洞：无大气/磁场/环系/卫星等固态天体概念，改列类型与备注
        if o.get("subtype"):
            feat_rows.append(("类型", o["subtype"]))
        if o.get("members"):
            feat_rows.append(("已知成员", o["members"]))
        if o.get("note"):
            feat_rows.append(("备注", o["note"]))
    else:
        if o.get("atmosphere"):
            feat_rows.append(("大气成分", o["atmosphere"]))
        # 三态里 None 表示「根本没有这项数据」，不再输出「未知」占位行；False 才是明确的「否」
        if o.get("magnetic_field") is not None:
            feat_rows.append(("全球磁场", fmt_yn(o["magnetic_field"])))
        if o.get("rings") is not None:
            feat_rows.append(("环系", fmt_yn(o["rings"])))
        if cat in STAR_LIKE:
            # 恒星/聚星系统补充：双星/聚星成员数（members）与备注（note）
            if o.get("members"):
                feat_rows.append(("已知成员", o["members"]))
            if o.get("note"):
                feat_rows.append(("备注", o["note"]))
    moons = o.get("moons") or {}
    if moons.get("count") is not None:
        notable = "、".join(
            f'<a href="../{s["id"]}/">{s["name"]}</a>' if s else nm
            for nm, s in ((nm, next((x for x in data_objs if x["name"] == nm), None)) for nm in (moons.get("notable") or [])))
        cell = f'{moons["count"]} 颗' + (f'（主要：{notable}）' if notable else "")
        feat_rows.append(("已确认卫星", cell))
    disc = o.get("discovery") or {}
    disc_str = disc.get("known_since") or (
        f'{disc.get("discoverer")}，{disc.get("year")} 年' if disc.get("discoverer") else None)
    if disc_str:
        feat_rows.append(("发现", disc_str))
    t = table_html(feat_rows, en_map)
    if t:
        blocks.append(("其他特征", "features", t))

    L.append("")  # 与 obj-parent 的 raw HTML 块显式分隔，避免被合并进同一块解析
    # P3：3D 交互可视化块（有覆盖才渲染；无则优雅降级）。放在 hero 正下方、数据栅格之前，
    # 让访客先看到该天体的真 3D / 尺寸对比，再读参数表；无覆盖的天体则不渲染（不占位置）。
    vb = viz_block(oid)
    if vb:
        L.append("")
        L.append(vb)
        L.append("")
    # 参数表装进同一个 grid：桌面双列、移动单列。进阶块用 <details> 默认折叠。
    # 输出为单个 raw HTML 块（块内不插空行，否则 Python-Markdown 会提前结束 HTML 块）。
    if blocks:
        L.append('<div class="obj-data-grid">')
        for block in blocks:
            title, anchor, t = block[:3]
            folded = len(block) > 3 and block[3]
            L.append('<section class="obj-data-block">')
            L.append(f'<h2 id="{anchor}">{title}</h2>')
            if folded:
                L.append('<details class="obj-advanced">'
                         '<summary><span class="obj-advanced-arrow" aria-hidden="true">▸</span>'
                         '<span data-en="Show density, gravity, temperature and more">'
                         '展开密度 / 重力 / 温度等</span></summary>')
                L.extend(t)
                L.append('</details>')
            else:
                L.extend(t)
            L.append('</section>')
        L.append('</div>')
        L.append("")

    L.append('<section class="obj-source">')
    L.append("  <h2>数据来源</h2>")
    registry = registry or {}
    links = []
    for s in o.get("sources") or []:
        entry = registry.get(s)
        if entry:
            links.append(f'<a href="{entry["url"]}" target="_blank" rel="noopener">{entry["name"]}</a>')
        else:
            links.append(s)
    srcs = "、".join(links) if links else "—"
    tier = {"authority": "权威机构", "exo_catalog": "权威星表", "manual": "人工核对",
            "llm_doubao": "AI 提取·待核", "llm_local": "AI 提取·待核"}.get(
        o.get("data_source"), o.get("data_source") or "—")
    tier_en = {"authority": "Authority", "exo_catalog": "Catalogue", "manual": "Curated",
               "llm_doubao": "AI-assisted", "llm_local": "AI-assisted"}.get(
        o.get("data_source"), o.get("data_source") or "—")
    L.append(f'  <p><span class="src-badge" data-en="{html_escape(tier_en, quote=True)}">'
             f'{html_escape(tier)}</span> 数据来源：{srcs}；核对日期：{o.get("verified") or "—"}。'
             f'数值整理自 NASA NSSDC / JPL / Wikipedia 等公开天文资料。'
             f'发现错误请到 <a href="{REPO_URL}/issues">GitHub Issues</a> 反馈。</p>')
    L.append("</section>")
    L.append("")

    entries = article_entries(root, o)
    if entries:
        for slug, title in entries:
            _, art_body = article_body(root, slug)
            if not art_body:
                continue
            L.append(f'<details class="obj-article" id="article-{slug}">')
            L.append('  <summary data-en="Further reading">延伸阅读</summary>')
            L.append('<div class="obj-article-body">')
            L.append(f'  <h2>{title}</h2>')
            L.append("")
            L.append(art_body)
            L.append("")
            L.append("</div>")
            L.append("</details>")
            L.append("")

    idx = order.index(oid)
    if idx > 0:
        prev = by_id[order[idx - 1]]
        L.append(f'<p class="obj-nav">← 上一颗：<a href="../{prev["id"]}/">{prev["name"]}</a></p>')
    if idx < len(order) - 1:
        nxt = by_id[order[idx + 1]]
        L.append(f'<p class="obj-nav">下一颗：<a href="../{nxt["id"]}/">{nxt["name"]}</a> →</p>')
    L.append("")
    illustrated = sum(1 for o in data_objs if o.get("image"))
    L.append(f'<p class="obj-version">数据版本 v{VERSION}（{VERIFIED} 核对）· {len(order)} 个天体（{illustrated} 已配图）</p>')
    L.append("")
    return "\n".join(L)


def build_data_page(data, objs):
    meta = data["meta"]
    L = []
    L.append("---")
    L.append('description: "下载天体数据库的天体数据集：%d 个天体的质量、半径、密度、温度、轨道与卫星数据，JSON 与 CSV 两种格式。"' % len(objs))
    L.append("---")
    L.append("")
    L.append("# 天体数据集")
    L.append("")
    L.append(f"本站收录的 {len(objs)} 个天体的结构化数据，提供 JSON 与 CSV 两种格式下载。"
             f"最近更新：{meta['updated']}。")
    L.append("")
    L.append('<div class="dl-cards">')
    L.append('  <a class="dl-card" href="../data/astro.json" download>')
    L.append("    <b>astro.json</b><span>完整数据（含来源与核对日期）</span>")
    L.append("  </a>")
    L.append('  <a class="dl-card" href="../data/astro_flat.csv" download>')
    L.append("    <b>astro_flat.csv</b><span>扁平表格（Excel 可直接打开）</span>")
    L.append("  </a>")
    L.append("</div>")
    L.append("")
    L.append("## 字段说明")
    L.append("")
    L.append("| 字段 | 含义 | 单位 |")
    L.append("|---|---|---|")
    L.append("| mass_kg | 质量 | kg |")
    L.append("| radius_km | 平均半径 | km |")
    L.append("| density_g_cm3 | 平均密度 | g/cm³ |")
    L.append("| mean_temp_c | 平均表面温度 | °C |")
    L.append("| albedo | 反照率（主值） | — |")
    L.append("| variants.albedo_bond / effective_temp_c / surface_temp_c | 口径变体（备查，不展示） | — / °C |")
    L.append("| surface_pressure_bar | 表面气压 | bar |")
    L.append("| inclination_deg / eccentricity | 轨道倾角 / 偏心率 | ° / — |")
    L.append("| semimajor_axis_km | 轨道半长轴 | km |")
    L.append("| orbital_period_days | 轨道周期 | 天 |")
    L.append("| moons.count | 已确认卫星数 | 颗 |")
    L.append("| sources / verified | 数据来源 / 核对日期 | — |")
    L.append("")
    L.append("## 许可与来源")
    L.append("")
    L.append(f"数值数据整理自 NASA NSSDC / JPL / Wikipedia 等公开天文资料（公共领域或自由许可）；一句话简介为本站原创撰写。")
    L.append("")
    # 「主要数据源：」与列表之间必须留空行，否则整段被 Markdown 塞进一个 <p>，
    # 既渲染不出 <ul>，也让 i18n.js 按整串精确匹配的数据层译表无法命中。
    L.append("主要数据源：")
    L.append("")
    for s in meta.get("primary_sources", []):
        L.append(f"- {s}")
    L.append("")
    # 中国传统星表（v2.13 导入）：NADC 石氏星经 + Stellarium 中国星空 + 古天文基础参考星表
    L.append('<h2 data-en="Chinese Traditional Star Catalogues">中国传统星表</h2>')
    L.append('<p data-en="Ancient Chinese star catalogues and the 28 lunar mansions, from NADC and Stellarium '
             '(CC BY 4.0 / CC BY-SA). The 28-mansion file links each determinative star to its site star id '
             '(hip_&lt;HIP&gt;), so it can be cross-referenced with the object data above by HIP.">'
             '中国古代星表与二十八宿数据，来自国家天文科学数据中心（NADC）与 Stellarium 中国星空'
             '（CC BY 4.0 / CC BY-SA）；二十八宿表中每颗距星都带站内恒星 id（hip_&lt;HIP&gt;），'
             '可与上方天体数据按 HIP 对应。</p>')
    L.append('<div class="dl-cards">')
    L.append('  <a class="dl-card" href="../data/xiu28.json" download>')
    L.append('    <b>xiu28.json</b><span data-en="28 lunar mansions: determinative star, HIP, ascension degree, '
             'epoch identifications (125 CE / 355 BCE)">二十八宿距星对照表（28 宿 · HIP · 去极度 · 断代证认）</span>')
    L.append("  </a>")
    L.append('  <a class="dl-card" href="../data/shi_star_catalog.json" download>')
    L.append('    <b>shi_star_catalog.json</b><span data-en="Shi\'s Star Catalogue main table · 120 rows">'
             '石氏星经主表（120 行）</span>')
    L.append("  </a>")
    L.append('  <a class="dl-card" href="../data/stellarium_chinese_asterisms.json" download>')
    L.append('    <b>stellarium_chinese_asterisms.json</b><span data-en="318 Chinese asterisms with bilingual names '
             'and HIP stick-figure lines">318 星官（中英文名 + HIP 连线）</span>')
    L.append("  </a>")
    L.append('  <a class="dl-card" href="../data/nadc_caafrc.json" download>')
    L.append('    <b>nadc_caafrc.json</b><span data-en="Chinese Ancient Astronomical Fundamental Reference Star '
             'Catalog · 15,537 stars · J2000.0">中国古天文基础参考星表（15,537 星 · J2000.0）</span>')
    L.append("  </a>")
    L.append('  <a class="dl-card" href="../data/sky-groups.json" download>')
    L.append('    <b>sky-groups.json</b><span data-en="Explorer filter groups: IAU 88 constellations + 31 Chinese '
             'sky regions (Three Enclosures + 28 lunar mansions) + 318 asterisms, with member HIP / site star ids">'
             '总览筛选分组：IAU 88 星座 + 31 古天区（三垣 + 二十八宿）+ 318 星官成员 HIP / 站内 id</span>')
    L.append("  </a>")
    L.append("</div>")
    L.append('<p data-en="Filtering convention: constellations follow IAU 88 (HYG con) and cover the whole sky. '
             'The Chinese tradition has three layers: 31 great regions (Three Enclosures + 28 lunar mansions), '
             'asterisms (Xingguan) nested inside them, and individual stars. Region assignment follows the '
             'Wikipedia / Hong Kong Space Museum table based on Dan Yuanzi\'s Bu Tian Ge and Yi Xiang Cheng; '
             'near-southern asterisms added in the late Ming are listed separately and do not belong to the 31 '
             'regions. Asterism membership combines Stellarium 318 asterism line vertices with the full Chinese '
             'star-name tables from d3-celestial (3,056 names) and Stellarium star_names.zh_CN.fab (3,230 names, '
             'including additional stars), matched strictly by HIP; ambiguous names are disambiguated by mansion '
             'or enclosure. Entries absent from the upstream authorities (e.g. "三师二") and members fainter than '
             'the HYG V=6.5 limit are not fabricated. Galaxies, nebulae and large-scale structures belong to no '
             'Chinese region (Unassigned). Zui uses the popular naming (λ Ori = Zui 1, φ1 Ori = Zui 2); the NADC '
             'Shi catalogue instead lists φ1 Ori as the determinative star.">'
             '筛选口径：星座采用 IAU 88（HYG con），铺满全天；中国传统分三层——31 个大天区（三垣 + 二十八宿）、'
             '区内嵌套的星官（星组）、以及单颗恒星。古天区归属依《步天歌》/《仪象考成》口径（维基《中西星名對照表》'
             '与香港太空馆英译），恒星经所属星官继承古天区；明代后期增补的近南极星官单列，不混入 31 大区。'
             '星官成员 = Stellarium 318 星官连线顶点 ∪ d3-celestial 全量中文星名（3,056 条）∪ Stellarium '
             'star_names.zh_CN.fab（3,230 条，含增星），按 HIP 精确匹配、同名以宿或垣消歧；上游权威源未收者'
             '（如「三师二」）及暗于 HYG V=6.5 上限的成员不补造。星系、星云、大尺度结构不属任何古天区，'
             '归入「无归属」。觜宿采用通行星名（λ Ori = 觜宿一、φ1 Ori = 觜宿二），NADC 石氏星经则以 '
             'φ1 Ori 为距星。</p>')
    L.append("")
    L.append("## 待补充")
    L.append("")
    L.append(f"{meta.get('pending', '—')}")
    L.append("")
    return "\n".join(L)


# 全站双语：分类英文名与 i18n.js 的 CATS 同口径
CAT_EN = {"star": "Star", "star_system": "Multiple Star System", "planet": "Planet", "dwarf_planet": "Dwarf planet",
          "moon": "Moon", "galaxy": "Galaxy", "nebula": "Nebula",
          "cluster": "Cluster", "black_hole": "Black hole",
          "structure": "Large-scale structure", "asteroid": "Asteroid",
          "comet": "Comet", "exoplanet": "Exoplanet"}
# 细分分类英译同样从 star_classes.py 派生，保持单一事实源
for _k, (_zh_en, _en_en, _color_en) in SC.STAR_CLASSES.items():
    CAT_EN[_k] = _en_en


def build_i18n_data(data):
    """docs/js/i18n-data.js — 全站双语数据（按 id 索引，不做名称匹配）。

    i18n.js 只读这份数据：天体名 / 分类 / 一句话简介的中英双份。
    tagline_en 缺省时该条只有中文，英文模式自动保留中文原文（安全降级）。
    fields 是数据层自由文本（类型细分 / 备注 / 大气 / 星座 / 影像署名 / 来源清单）
    的精确整串译表，按 astro.json 的 id + 字段从 i18n_fields.json 构造：
    运行时只做「中文原文整串相等」查找，不是名称模糊匹配。
    """
    objs = data["objects"]
    by_id = {o["id"]: o for o in objs}
    fields = {}
    for oid, fmap in FIELD_EN.get("objects", {}).items():
        src = by_id.get(oid, {})
        for f, en in fmap.items():
            zh = src.get(f)
            if isinstance(zh, str) and zh and isinstance(en, str) and en:
                fields[zh] = en
    for zh, en in zip(data["meta"].get("primary_sources", []),
                      FIELD_EN.get("meta", {}).get("primary_sources", [])):
        if en:
            fields[zh] = en
    p_zh = data["meta"].get("pending")
    p_en = FIELD_EN.get("meta", {}).get("pending")
    if p_zh and p_en:
        fields[p_zh] = p_en
    payload = {
        "names": {o["id"]: [o["name"], o["name_en"]] for o in objs},
        "cats": {k: [CAT_ZH[k], CAT_EN[k]] for k in CAT_ZH},
        "cons": {c["abbr"]: [c["zh"], c["en"]] for c in CON_CONSTS.values()},
        "xiu": {r["key"]: [r["zh"], r["en"]] for r in XIU_ROWS},
        "asterisms": {
            a["id"]: [
                f'{XIU_META[a["region"]]["zh"]} · {a["display"]}' if a["region"] in XIU_META
                else f'近南极 · {a["display"]}',
                f'{a["en"] or a["display"]} ({XIU_META[a["region"]]["en"] if a["region"] in XIU_META else "Southern Circumpolar Region"})',
            ]
            for a in ASTERISMS
        },
        "taglines": {o["id"]: [o["tagline"], o.get("tagline_en") or None]
                     for o in objs if o.get("tagline")},
        "fields": fields,
    }
    return ("/* 由 scripts/gen_pages.py 从 docs/data/astro.json 生成，请勿手改 */\n"
            "window.SITE_I18N_DATA = "
            + json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + ";\n")


def build_catalog_object(s, meta):
    """目录级恒星详情页（HYG v3.7，独立 URL /catalog/<id>/）。

    与 223 精档刻意分开：id 命名空间 hip_*、独立来源角标、只列星表实测字段。
    质量/半径/温度星表没有 → 不出这些行（准确性铁律：真未知留空）。
    双语用 data-en 属性精确给出，避免中文名机器翻译。
    """
    L = []
    name, name_en, con_line, con_en_line = bright_names(s)
    # 目录页只显示一种语言的名字；有权威中文名的用中文，英文名保留在 data-en
    L.append("---")
    L.append(f'description: "{name}（HIP {s["hip"]}）的观测数据：视星等 {s.get("mag") or "—"}、'
             f'光谱型 {s.get("spect") or "—"}、距离 {s.get("dist_ly") or "—"} 光年。'
             f'数据来自 HYG Database v3.7（CC BY-SA 4.0）。"')
    L.append("hide:")
    L.append("  - toc")
    L.append("---")
    L.append("")
    L.append('<div class="obj-hero cat-hero%s">' % card_sky_class(s["id"], "star"))
    L.append(f'  <img class="cat-tex" src="../../{ai_star_tex(s["id"], s["tex"], s.get("mag"))}" '
             f'alt="{html_escape(name, quote=True)} 示意图" width="600" height="600" loading="lazy">')
    cls = SC.class_of_bright(s)
    cls_zh, cls_en = SC.names(cls)
    L.append('  <div class="obj-hero-info">')
    L.append(f'    <span class="astro-badge {cls}" data-en="{html_escape(cls_en, quote=True)}">{cls_zh}</span>')
    # 目录页只显示一种语言的名字（沿用「卡片单名」规则）；small 是分类副标题，不参与名称互换
    L.append(f'    <h1><span class="cat-name" data-en="{html_escape(name_en, quote=True)}">'
             f'{html_escape(name)}</span> <small class="cat-kind" data-en="{html_escape(cls_en, quote=True)} · HYG v3.7">'
             f'{cls_zh} · HYG v3.7</small></h1>')
    L.append(f'    <p class="obj-tagline" data-cat-id="{s["id"]}" '
             f'data-en="{html_escape(con_en_line, quote=True)} · HIP {s["hip"]}">'
             f'{html_escape(con_line)} · HIP {s["hip"]}</p>')
    L.append("  </div>")
    L.append("</div>")
    L.append("")
    abbr, reg, ast_id = sky_of_star(s)
    L.extend(sky_intro_block(abbr, reg, ast_id, con_line, con_en_line, name, name_en))
    CAT_ROW_EN = {"视星等": "Apparent magnitude", "绝对星等": "Absolute magnitude",
                  "距离": "Distance", "光谱型": "Spectral type", "光度（V 波段）": "Luminosity (V band)",
                  "色指数 B−V": "Colour index B−V", "赤经 J2000": "Right ascension J2000",
                  "赤纬 J2000": "Declination J2000", "HIP 编号": "HIP number",
                  "HD 编号": "HD number", "古天区": "Chinese Region", "星官": "Chinese Asterism"}
    dist_zh = f'{s["dist_ly"]:g} 光年' if s.get("dist_ly") is not None else None
    dist_en = f'{s["dist_ly"]:g} light-years' if s.get("dist_ly") is not None else None
    reg_zh = XIU_META[reg]["zh"] if reg in XIU_META else None
    reg_en = XIU_META[reg]["en"] if reg in XIU_META else None
    ast_zh = AST_META[ast_id]["display"] if ast_id in AST_META else None
    ast_en = (AST_META[ast_id]["en"] or ast_zh) if ast_id in AST_META else None
    rows = [
        ("视星等", s.get("mag")),
        ("绝对星等", s.get("absmag")),
        ("距离", dist_zh),
        ("光谱型", s.get("spect")),
        ("光度（V 波段）", f'{s["lum"]:g} L☉' if s.get("lum") is not None else None),
        ("色指数 B−V", s.get("ci")),
        ("赤经 J2000", f'{s["ra_deg"]:g}°' if s.get("ra_deg") is not None else None),
        ("赤纬 J2000", f'{s["dec_deg"]:g}°' if s.get("dec_deg") is not None else None),
        ("HIP 编号", s["hip"]),
        ("HD 编号", s.get("hd")),
        ("古天区", reg_zh),
        ("星官", ast_zh),
    ]
    # data-en 按「中文原文 → 英文」精确给出；数值型只有「距离」带单位需译
    cell_en = {dist_zh: dist_en} if dist_zh and dist_en else {}
    if reg_zh and reg_en:
        cell_en[reg_zh] = reg_en
    if ast_zh and ast_en:
        cell_en[ast_zh] = ast_en
    t = table_html(rows, cell_en, head_en=("参数", "Value"), row_head_en=CAT_ROW_EN)
    L.append('<section class="obj-data-block">')
    L.append('  <h2 data-en="Observed parameters">观测参数</h2>')
    L.extend(t)
    L.append("</section>")
    L.append("")

    # 推算参数：HYG 星表没有物理量，这里用物理公式从实测值推算，逐行给依据
    est = s.get("estimate") or {}
    est_rows, est_notes = [], []
    # 展示单位与全站统一：直径按 km、质量按 kg、温度按 K（太阳倍数 / M☉ 由 fmt_* 自动括注），
    # 不再单独使用 R☉ / M☉，避免与精档详情页两套口径。
    r_km = (est.get("radius_sun") or {}).get("radius_km")
    if r_km is None and (est.get("radius_sun") or {}).get("value") is not None:
        r_km = est["radius_sun"]["value"] * R_SUN_KM
    m_kg = (est.get("mass_sun") or {}).get("mass_kg")
    if m_kg is None and (est.get("mass_sun") or {}).get("value") is not None:
        m_kg = est["mass_sun"]["value"] * M_SUN_KG
    t_c = (est.get("temp_k") or {}).get("temp_c")
    if t_c is None and (est.get("temp_k") or {}).get("value") is not None:
        t_c = est["temp_k"]["value"] - 273.15
    lum_bol = (est.get("lum_bol_sun") or {}).get("value")
    if lum_bol is not None:
        e = est.get("lum_bol_sun") or {}
        est_rows.append(("热光度（推算）", f"≈{lum_bol:,.0f} L☉"))
        est_notes.append(f'<li><b>热光度</b>：{e.get("method") or "—"}（置信度：{e.get("confidence")}）</li>')
    if m_kg is not None:
        e = est.get("mass_sun") or {}
        est_rows.append(("质量（推算）", f"≈{fmt_mass(m_kg, 'star')}"))
        est_notes.append(f'<li><b>质量</b>：{e.get("method") or "—"}（置信度：{e.get("confidence")}）</li>')
    if r_km is not None:
        e = est.get("radius_sun") or {}
        est_rows.append(("直径（推算）", f"≈{fmt_diameter(r_km, 'star')}"))
        est_notes.append(f'<li><b>直径</b>：{e.get("method") or "—"}（置信度：{e.get("confidence")}）</li>')
    if t_c is not None:
        e = est.get("temp_k") or {}
        est_rows.append(("有效温度（推算）", f"≈{fmt_temp(t_c, 'star')}"))
        est_notes.append(f'<li><b>有效温度</b>：{e.get("method") or "—"}（置信度：{e.get("confidence")}）</li>')
    if est.get("mass_unavailable"):
        est_rows.append(("质量（推算）", "—"))
        est_notes.append(f'<li><b>质量</b>：{est["mass_unavailable"].get("reason")}</li>')
    # 分类依据：光谱型 -> 一维演化阶段；颜色只作副标（不进筛选键）
    cls_zh, cls_en = SC.names(cls)
    spec = s.get("spect") or "—"
    col_zh = SC.color_zh(str(spec))
    col_part = f"，颜色：{col_zh}" if col_zh else ""
    col_part_en = f", colour: {SC.color_zh_en(str(spec))}" if col_zh else ""
    if cls in ("main_sequence", "subgiant", "giant", "supergiant"):
        if SC.has_luminosity_class(str(spec)):
            stage_basis_zh, stage_basis_en = "按 MK 光度级判定", "luminosity class from MK classification"
        elif est.get("radius_sun"):
            rsun = (est.get("radius_sun") or {}).get("value")
            stage_basis_zh = f"光谱型未标光度级，按推算半径 ≈{rsun:g} R☉ 判定"
            stage_basis_en = (f"no luminosity class in spectral type; inferred from estimated radius "
                              f"≈{rsun:g} R☉")
        else:
            stage_basis_zh, stage_basis_en = "光谱型未标光度级且缺推算半径，回退主序星", \
                "no luminosity class and no estimated radius; fallback to main sequence"
    else:
        stage_basis_zh, stage_basis_en = "按光谱型 / 特殊类别判定", "spectral type / special class"
    est_notes.insert(0,
        f'<li data-en="Type: spectral type {html_escape(str(spec), quote=True)} &rarr; {html_escape(cls_en, quote=True)}'
        f'{html_escape(col_part_en, quote=True)} ({html_escape(stage_basis_en, quote=True)})">'
        f'<b>类型</b>：光谱型 {html_escape(str(spec))} → {cls_zh}{col_part}'
        f'（{stage_basis_zh}）</li>')
    if est_rows:
        est_en = {"热光度（推算）": "Bolometric luminosity (estimated)",
                  "质量（推算）": "Mass (estimated)", "直径（推算）": "Diameter (estimated)",
                  "有效温度（推算）": "Effective temperature (estimated)"}
        L.append('<section class="obj-data-block obj-estimated">')
        L.append('  <h2 data-en="Estimated parameters">推算参数 <span class="est-flag">估算</span></h2>')
        L.extend(table_html(est_rows, head_en=("参数", "Value"), row_head_en=est_en))
        L.append('  <ul class="est-methods">')
        L.extend("    " + n for n in est_notes)
        L.append('  </ul>')
        L.append('  <p class="est-disclaimer" data-en="Estimated, not directly measured. See method above.">'
                 '以上均为推算值，非直接测量；依据见上。'
                 '</p>')
        L.append("</section>")
        L.append("")

    L.append('<section class="obj-source cat-source">')
    L.append('  <h2 data-en="Source">数据来源</h2>')
    est_sentence = ('物理量由实测的色指数、距离与星等按物理公式推算，依据见上。'
                    if est_rows else
                    '本星缺少可靠的色指数 / 距离 / 星等，无法推算质量 / 直径 / 温度，不参与天体大小对比。')
    est_sentence_en = ('Physical parameters are inferred from observed colour index, distance and magnitude; '
                       'methods are listed above.' if est_rows else
                       'This star lacks reliable colour index, distance or magnitude to infer mass, diameter '
                       'or temperature; it is excluded from the size comparison tool.')
    L.append(f'  <p><span class="src-badge" data-en="HYG v3.7 · CC BY-SA 4.0">权威星表 · HYG v3.7</span> '
             f'<a href="{meta["url"]}" target="_blank" rel="noopener">HYG Database v3.7</a>'
             f'（CC BY-SA 4.0）。视星等 ≤ {meta["mag_limit"]:g} 且有唯一 HIP 编号。'
             f'<span data-en="{html_escape(est_sentence_en, quote=True)}">{est_sentence}</span></p>')
    L.append("</section>")
    L.append("")
    L.append('<p class="obj-version" data-en="%s">%s</p>' % (
        "Data source: HYG Database v3.7 · Generated by import_hyg.py",
        "数据来源：HYG Database v3.7 · 由 import_hyg.py 生成"))
    L.append("")
    return "\n".join(L)


def build_csv(objs):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["id", "name", "name_en", "category", "parent", "mass_kg", "radius_km",
                "density_g_cm3", "mean_temp_c", "semimajor_axis_km", "orbital_period_days",
                "moons_count", "verified"])
    for o in objs:
        ph, orb = o.get("physical") or {}, o.get("orbit") or {}
        w.writerow([o["id"], o["name"], o["name_en"], o["category"], o.get("parent") or "",
                    ph.get("mass_kg") if ph.get("mass_kg") is not None else "",
                    ph.get("radius_km") if ph.get("radius_km") is not None else "",
                    ph.get("density_g_cm3") if ph.get("density_g_cm3") is not None else "",
                    ph.get("mean_temp_c") if ph.get("mean_temp_c") is not None else "",
                    orb.get("semimajor_axis_km") if orb.get("semimajor_axis_km") is not None else "",
                    orb.get("orbital_period_days") if orb.get("orbital_period_days") is not None else "",
                    (o.get("moons") or {}).get("count") if (o.get("moons") or {}).get("count") is not None else "",
                    o.get("verified") or ""])
    return buf.getvalue()


# ---- 纯静态站点外壳（替代 MkDocs Material） ----
SITE_URL = "https://astro-blog-eqt.pages.dev/"
ASSET_VERSION = "6.5"
SITE_TITLE = "天体数据库"

PAGE_TEMPLATE = """<!doctype html>
<html lang="zh-CN" data-theme="dark" data-lang="zh">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>%%TITLE%%</title>
  <meta name="description" content="%%DESC%%">
  <meta name="theme-color" content="#0a0b0f">
  <link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E%3Cdefs%3E%3ClinearGradient id='g' x1='0' y1='0' x2='1' y2='1'%3E%3Cstop offset='0' stop-color='%23a78bfa'/%3E%3Cstop offset='1' stop-color='%2367e8f9'/%3E%3C/linearGradient%3E%3C/defs%3E%3Crect width='64' height='64' rx='16' fill='url(%23g)'/%3E%3Ctext x='32' y='46' font-family='Arial,sans-serif' font-size='38' font-weight='800' text-anchor='middle' fill='%230a0b0f'%3E%E2%9C%A6%3C/text%3E%3C/svg%3E">
  <script>
    (function () {
      var d = document.documentElement;
      try {
        var q = new URLSearchParams(location.search);
        var qt = q.get('theme');
        var t = (qt === 'light' || qt === 'dark') ? qt : localStorage.getItem('yf-theme');
        if (t === 'light' || t === 'dark') d.setAttribute('data-theme', t);
        if (qt === 'light' || qt === 'dark') localStorage.setItem('yf-theme', qt);
        var ql = q.get('lang');
        if (ql === 'en' || ql === 'zh') {
          localStorage.setItem('astro-site-lang', ql);
          localStorage.setItem('yf-lang', ql);
        }
        var sl = localStorage.getItem('astro-site-lang');
        if (sl === 'en' || sl === 'zh') {
          d.setAttribute('lang', sl === 'en' ? 'en' : 'zh-CN');
          d.setAttribute('data-lang', sl);
        }
      } catch (e) { /* ignore */ }
    })();
  </script>
  <!-- 共享侧栏：单一来源在 yufeng 仓库；异步加载，不阻塞首屏与 DOMContentLoaded -->
  <!-- 关键布局内联：侧栏宽度 + body 留白，避免远程 CSS 到达后布局跳动 -->
  <style>
    :root { --rail-w: 244px; }
    body { padding-left: var(--rail-w); }
    body.rail-collapsed { --rail-w: 92px; }
    @media (max-width: 860px) { body { padding-left: 0; } }
  </style>
  <link rel="preload" as="style" href="https://yufeng-8x3.pages.dev/rail.css" onload="this.onload=null;this.rel='stylesheet'">
  <noscript><link rel="stylesheet" href="https://yufeng-8x3.pages.dev/rail.css"></noscript>
  <script>
    (function () {
      var s = document.createElement("script");
      s.src = "https://yufeng-8x3.pages.dev/rail.js";
      s.setAttribute("data-current", "astro-blog");
      s.async = true;
      document.head.appendChild(s);
    })();
  </script>
  <link rel="stylesheet" href="%%ROOT%%stylesheets/base.css?v=%%VER%%">
  <link rel="stylesheet" href="%%ROOT%%stylesheets/site.css?v=%%VER%%">
</head>
<body class="astro-site" data-page="%%PAGE_KIND%%">
  <header class="site-header">
    <div class="site-header-inner">
      <div class="topbar-brand">
        <a class="site-brand" href="%%ROOT%%" aria-label="天体数据库 · 首页">
          <span class="site-brand-mark" aria-hidden="true">✦</span>
          <span class="site-brand-name" data-en="Celestial Database">天体数据库</span>
        </a>
      </div>
      <nav class="site-tabs" aria-label="主导航">
        <a class="site-tab%%ACTIVE_OVERVIEW%%" href="%%ROOT%%"%%CURRENT_OVERVIEW%% data-en="Object Explorer">天体总览</a>
        <a class="site-tab%%ACTIVE_COMPARE%%" href="%%ROOT%%compare/"%%CURRENT_COMPARE%% data-en="Size Comparison">天体对比</a>
      </nav>
      <div class="site-controls">
        <div class="site-search" id="site-search" role="search">
          <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="10.8" cy="10.8" r="6.8"></circle><path d="m16 16 4.5 4.5"></path></svg>
          <input id="site-search-input" class="site-search-input" type="search" placeholder="搜索天体、分类或简介…" aria-label="全站搜索" autocomplete="off" spellcheck="false">
          <div class="site-search-results" id="site-search-results" hidden></div>
        </div>
        <button id="site-lang-btn" class="site-lang-btn" type="button" aria-label="切换显示语言" title="切换显示语言"><span class="sl-zh">中</span><span class="sl-sep">/</span><span class="sl-en">EN</span></button>
        <button id="theme-toggle" class="theme-toggle" type="button" aria-label="切换浅色模式" title="切换浅色模式">
          <svg class="sun" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="12" cy="12" r="4.5"></circle><path d="M12 2v2.5M12 19.5V22M4.2 4.2l1.8 1.8M18 18l1.8 1.8M2 12h2.5M19.5 12H22M4.2 19.8 6 18M18 6l1.8-1.8"></path></svg>
          <svg class="moon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M20 15A8 8 0 1 1 10 5a6.5 6.5 0 0 0 10 10Z"></path></svg>
        </button>
      </div>
    </div>
  </header>

  <main class="md-main">
    <div class="md-grid">
      <div class="md-typeset">
%%BODY%%
      </div>
    </div>
  </main>

  <footer class="site-footer">
    <div class="site-footer-inner">
      <div class="md-copyright"><span data-en="Data: NASA NSSDC / JPL / HYG v3.7 (CC BY-SA 4.0) etc.">数据：NASA NSSDC / JPL / HYG v3.7（CC BY-SA 4.0）等公开天文源</span> · <a href="https://github.com/yufengwolf/astro-blog" target="_blank" rel="noopener">GitHub</a></div>
    </div>
  </footer>

  <script>window.SITE_ROOT = "%%ROOT%%"; window.SITE_ASSET_VERSION = "%%VER%%";</script>
  <script src="%%ROOT%%js/i18n-data.js?v=%%VER%%"></script>
  <script src="%%ROOT%%js/i18n.js?v=%%VER%%"></script>
  <script src="%%ROOT%%js/site-shell.js?v=%%VER%%"></script>
  <script src="%%ROOT%%js/astro-explore.js?v=%%VER%%"></script>
  <script src="%%ROOT%%js/compare.js?v=%%VER%%"></script>
  <script src="%%ROOT%%js/solar-embed.js?v=%%VER%%"></script>
  <script src="%%ROOT%%js/object-modal.js?v=%%VER%%"></script>
</body>
</html>
"""

_MD = md_lib.Markdown(
    extensions=["markdown.extensions.tables", "markdown.extensions.attr_list",
                "markdown.extensions.md_in_html"],
    output_format="html5",
)


def split_front_matter(text):
    """拆出 YAML frontmatter 的 description 与正文，避免 Python-Markdown 把 frontmatter 当正文。"""
    desc = ""
    m = re.match(r"\A---[ \t]*\n(.*?)\n---[ \t]*\n?", text, re.S)
    if not m:
        return desc, text
    fm = m.group(1)
    dm = re.search(r'^description:[ \t]*(?:"([^"]*)"|\'([^\']*)\'|(.+))$', fm, re.M)
    if dm:
        desc = (dm.group(1) or dm.group(2) or dm.group(3) or "").strip()
    return desc, text[m.end():]


def markdown_to_html(text):
    """把生成页正文（raw HTML + 少量 Markdown）转成静态 HTML。"""
    _MD.reset()
    return _MD.convert(text)


def build_modal_fragment(md_text):
    """把详情 Markdown 转成可直接注入首页弹窗的 HTML 片段。

    生成器仍复用 build_object / build_catalog_object 的同一套排版与 data-en 标记，
    只改写相对路径：图片 assets/ 提到站根，内部天体链接改为 ?object=<id>。
    """
    _, body_md = split_front_matter(md_text)
    html = markdown_to_html(body_md).strip()
    html = html.replace("../../assets/", "assets/")
    html = html.replace("../assets/", "assets/")
    html = re.sub(r'href="\.\./([A-Za-z0-9_\-]+)/"', r'href="?object=\1"', html)
    html = html.replace("../../", "")
    return html


def render_page(md_text, *, page_title, active="", root="", page_kind="page", description=""):
    fm_desc, body_md = split_front_matter(md_text)
    desc = description or fm_desc or "天体数据库：可筛选、可排序的天体数据、对比与科普内容。"
    body_html = markdown_to_html(body_md).strip()
    title = page_title if page_title else SITE_TITLE
    html = PAGE_TEMPLATE
    replacements = {
        "%%TITLE%%": html_escape(title, quote=True),
        "%%DESC%%": html_escape(desc, quote=True),
        "%%ROOT%%": root,
        "%%VER%%": ASSET_VERSION,
        "%%PAGE_KIND%%": page_kind,
        "%%BODY%%": body_html,
        "%%ACTIVE_OVERVIEW%%": " is-active" if active == "overview" else "",
        "%%ACTIVE_COMPARE%%": " is-active" if active == "compare" else "",
        "%%CURRENT_OVERVIEW%%": ' aria-current="page"' if active == "overview" else "",
        "%%CURRENT_COMPARE%%": ' aria-current="page"' if active == "compare" else "",
    }
    for k, v in replacements.items():
        html = html.replace(k, v)
    return html


def build_search_index(data, bright=None, dedup_ids=None, hyg=None):
    """生成全站轻量搜索索引：每条 [url, 中文名, 英文名, 中文分类, 英文分类, 中文简介, 英文简介]。"""
    dedup_ids = dedup_ids or set()
    items = [
        ["", "天体总览", "Object Explorer", "页面", "Page",
         "收录全部天体的可筛选、可排序总览", "Filterable, sortable overview of all objects"],
        ["compare/", "天体对比", "Size Comparison", "页面", "Page",
         "按真实直径比例对比两个天体的大小、体积与质量", "Compare two objects by true diameter, volume and mass"],
        ["data/", "天体数据集", "Dataset", "页面", "Page",
         "下载天体结构化数据 JSON 与扁平 CSV", "Download structured JSON and flat CSV datasets"],
    ]
    for o in data["objects"]:
        cls = SC.class_of_object(o)
        items.append([
            f"?object={o['id']}",
            o.get("name") or "",
            o.get("name_en") or o.get("name") or "",
            CAT_ZH.get(cls, cls),
            CAT_EN.get(cls, cls),
            o.get("tagline") or "",
            o.get("tagline_en") or "",
        ])
    for s in (hyg or bright or {}).get("stars", []):
        if s["id"] in dedup_ids:
            continue
        name, name_en, con_line, con_en_line = bright_names(s)
        cls = SC.class_of_bright(s)
        desc_zh = con_line + f" · HIP {s['hip']}"
        desc_en = con_en_line + f" · HIP {s['hip']}"
        items.append([
            f"?object={s['id']}", name, name_en,
            CAT_ZH.get(cls, cls), CAT_EN.get(cls, cls),
            desc_zh, desc_en,
        ])
    return json.dumps({"version": VERSION, "items": items}, ensure_ascii=False, separators=(",", ":"))


def build_sitemap(urls):
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for u in urls:
        lines.append(f"  <url><loc>{html_escape(u)}</loc></url>")
    lines.append("</urlset>")
    return "\n".join(lines) + "\n"


def build_404_page(root="/"):
    body = (
        '<div class="astro-hero">'
        '<h1>页面未找到</h1>'
        '<p class="astro-hero-sub" data-en="The page you requested does not exist.">'
        '你访问的页面不存在，或天体条目已被重命名。</p>'
        '<p class="astro-hero-links"><a href="/" data-en="Back to Object Explorer">'
        '返回天体总览</a><span class="sep">·</span>'
        '<a href="/compare/" data-en="Size Comparison">天体对比</a></p>'
        '</div>'
    )
    html = PAGE_TEMPLATE
    repl = {
        "%%TITLE%%": "页面未找到 · 天体数据库",
        "%%DESC%%": "页面未找到",
        "%%ROOT%%": root,
        "%%VER%%": ASSET_VERSION,
        "%%PAGE_KIND%%": "404",
        "%%BODY%%": body,
        "%%ACTIVE_OVERVIEW%%": "",
        "%%ACTIVE_COMPARE%%": "",
        "%%CURRENT_OVERVIEW%%": "",
        "%%CURRENT_COMPARE%%": "",
    }
    for k, v in repl.items():
        html = html.replace(k, v)
    return html


data_objs = []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(Path(__file__).resolve().parent.parent))
    ap.add_argument("--check", action="store_true", help="只校验产物与 JSON 同步，不写盘")
    args = ap.parse_args()
    root = Path(args.root)
    # 目录级亮星：HYG v3.7 中有专名/拜耳编号的 1539 颗（全量估算的子集）。
    # 肉眼星全表：8870 颗全部带估算物理量（与亮星同口径），去重后与精档共同排序/对比。
    # 与精档靠专名/HIP 去重（27 颗以精档为准），避免同一天体两张卡。
    cat_path = root / "docs" / "data" / "catalog-bright.json"
    cat = json.loads(cat_path.read_text(encoding="utf-8")) if cat_path.exists() else None
    hyg_path = root / "docs" / "data" / "catalog-hyg-estimated.json"
    if not hyg_path.exists():
        hyg_path = root / "docs" / "data" / "catalog-hyg.json"
    hyg = json.loads(hyg_path.read_text(encoding="utf-8")) if hyg_path.exists() else None
    import os
    cat_limit = int(os.environ.get("HYG_LIMIT", "0"))
    if cat and cat_limit > 0:
        cat = dict(cat, stars=cat["stars"][:cat_limit])
    if hyg and cat_limit > 0:
        hyg = dict(hyg, stars=hyg["stars"][:cat_limit])
    data = load_data(root)
    objs = data["objects"]
    data_objs[:] = objs
    by_id = {o["id"]: o for o in objs}
    order = [o["id"] for o in objs]

    # 去重：name_en / name 匹配 HYG proper（27 颗），+ 从 note/tagline 抠 HIP 编号
    import re as _re
    def _norm(s):
        return _re.sub(r"[^a-z0-9]", "", str(s).lower())
    bright_by_name = {_norm(s["proper"]): s["id"] for s in (cat or {}).get("stars", []) if s.get("proper")}
    bright_by_hip = {s["hip"]: s["id"] for s in (cat or {}).get("stars", [])}
    dedup_ids = set()
    for o in objs:
        # 仅恒星/聚星系统按专名去重：专名相同才视为同一天体。
        # 卫星/行星同名但不同天体（如土卫十五 Atlas 与昴星团星 Atlas）不得误去重。
        if o.get("category") in STAR_LIKE:
            for key in (o.get("name_en"), o.get("name")):
                if key and _norm(key) in bright_by_name:
                    dedup_ids.add(bright_by_name[_norm(key)])
        blob = json.dumps(o, ensure_ascii=False)
        for mm in _re.finditer(r"HIP[-\s]?(\d+)", blob, _re.I):
            if int(mm.group(1)) in bright_by_hip:
                dedup_ids.add(bright_by_hip[int(mm.group(1))])
    print(f"[dedup] {len(dedup_ids)} 颗亮星与精档重复，总览以精档为准")
    global VIZ_MANIFEST
    VIZ_MANIFEST = load_viz_manifest(root)

    pages = {}
    cards = build_cards(data, cat, dedup_ids, hyg)
    index_md = build_index(data, cat, dedup_ids, cards, hyg)
    pages["site/index.html"] = render_page(
        index_md, page_title="天体数据库 · 天体总览", active="overview",
        root="", page_kind="index")
    compare_payload = sizecompare_payload(objs, cat, dedup_ids, hyg)
    compare_count = len(json.loads(compare_payload)["rows"])
    compare_md = build_compare(data, compare_count)
    pages["site/compare/index.html"] = render_page(
        compare_md, page_title="天体对比 · 天体数据库", active="compare",
        root="../", page_kind="compare")
    outputs_init = {"site/data/sizecompare.json": compare_payload}
    data_md = build_data_page(data, objs)
    pages["site/data/index.html"] = render_page(
        data_md, page_title="天体数据集 · 天体数据库", active="",
        root="../", page_kind="data")
    # 详情内容不再生成独立页面：按需分片输出 HTML 片段，由首页弹窗懒加载。
    # 精档天体共用一份 details-objects.json；亮星按光谱分类拆分成多个小分片，
    # 避免首开某颗亮星时下载全部 1,539 条详情。
    detail_manifest = {"version": VERSION, "files": {}}
    object_details = {}
    for o in objs:
        oid = o["id"]
        page_md = build_object(root, o, by_id, order, data.get("source_registry") or {})
        object_details[oid] = build_modal_fragment(page_md)
        detail_manifest["files"][oid] = "data/details-objects.json"
    pages["site/404.html"] = build_404_page("/")
    outputs = dict(pages, **outputs_init)
    # 卡片清单拆为轻量元数据索引 + 按默认排序（直径 ↓）划分的 HTML 分片，
    # 首屏只拉索引与第 0 片，后续按当前页所需分片惰性加载。
    default_sorted = sorted(cards, key=lambda c: (c[0]["radius"] is None,
                                                  -(c[0]["radius"] if c[0]["radius"] is not None else 0)))
    card_index = []
    card_chunks = []
    for i, (meta, html) in enumerate(default_sorted):
        ci = i // CARD_CHUNK_SIZE
        card_index.append(dict(meta, chunk=ci))
        while len(card_chunks) <= ci:
            card_chunks.append({})
        card_chunks[ci][meta["id"]] = html
    outputs["site/data/cards.json"] = json.dumps(
        {"version": VERSION, "pageSize": PAGE_SIZE, "total": len(card_index),
         "cards": card_index},
        ensure_ascii=False, separators=(",", ":"))
    for ci, html_map in enumerate(card_chunks):
        outputs[f"site/data/cards-chunk-{ci:02d}.json"] = json.dumps(
            {"version": VERSION, "html": html_map},
            ensure_ascii=False, separators=(",", ":"))
    outputs["site/data/details-objects.json"] = json.dumps(
        {"version": VERSION, "items": object_details}, ensure_ascii=False, separators=(",", ":"))
    catalog_chunks = {}
    cat_page_count = 0
    if cat:
        for s in cat["stars"]:
            page_md = build_catalog_object(s, cat["meta"])
            frag = build_modal_fragment(page_md)
            cls = SC.class_of_bright(s)
            catalog_chunks.setdefault(cls, {})[s["id"]] = frag
            cat_page_count += 1
        for cls, items in catalog_chunks.items():
            rel = f"data/details-catalog-{cls}.json"
            outputs[f"site/{rel}"] = json.dumps(
                {"version": VERSION, "items": items}, ensure_ascii=False, separators=(",", ":"))
            for sid in items:
                detail_manifest["files"][sid] = rel
    # 目录星（无估算）：按光谱类细分，每片最多 DETAIL_CHUNK_SIZE 条，避免单片过大。
    if hyg:
        bright_ids = {s["id"] for s in (cat or {}).get("stars", [])}
        raw_chunks = {}
        for s in hyg["stars"]:
            if s["id"] in bright_ids or s["id"] in dedup_ids:
                continue
            page_md = build_catalog_object(s, hyg["meta"])
            frag = build_modal_fragment(page_md)
            cls = SC.class_of_bright(s)
            bucket = raw_chunks.setdefault(cls, [])
            bucket.append((s["id"], frag))
        for cls, items in raw_chunks.items():
            for start in range(0, len(items), DETAIL_CHUNK_SIZE):
                part = items[start:start + DETAIL_CHUNK_SIZE]
                idx = start // DETAIL_CHUNK_SIZE
                rel = f"data/details-catalog-raw-{cls}-{idx:02d}.json"
                outputs[f"site/{rel}"] = json.dumps(
                    {"version": VERSION, "items": dict(part)},
                    ensure_ascii=False, separators=(",", ":"))
                for sid, _ in part:
                    detail_manifest["files"][sid] = rel
    outputs["site/data/details-manifest.json"] = json.dumps(
        detail_manifest, ensure_ascii=False, separators=(",", ":"))
    outputs["site/js/i18n-data.js"] = build_i18n_data(data)
    outputs["site/data/astro_flat.csv"] = build_csv(objs)
    outputs["site/search-index.json"] = build_search_index(data, cat, dedup_ids, hyg)
    # 详情已改为弹窗：sitemap 只保留可独立索引的核心页面，不再提交旧详情 URL。
    sitemap_urls = [SITE_URL, SITE_URL + "compare/", SITE_URL + "data/"]
    outputs["site/sitemap.xml"] = build_sitemap(sitemap_urls)

    if args.check:
        stale = []
        for rel, content in outputs.items():
            p = root / rel
            norm = content.replace("\r\n", "\n")
            if not p.exists() or p.read_text(encoding="utf-8").replace("\r\n", "\n") != norm:
                stale.append(rel)
        if stale:
            print("以下产物与 astro.json 不同步：")
            for s in stale[:30]:
                print(f"  - {s}")
            if len(stale) > 30:
                print(f"  ... 另有 {len(stale) - 30} 个文件")
            print("请运行 python scripts/gen_pages.py 重新生成")
            return 1
        print(f"站点产物同步校验通过（{len(outputs)} 个文件）✓")
        return 0

    site_dir = root / "site"
    if site_dir.exists():
        shutil.rmtree(site_dir)
    site_dir.mkdir(parents=True, exist_ok=True)
    docs_dir = root / "docs"
    for sub in ("assets", "data", "js", "stylesheets"):
        src = docs_dir / sub
        if src.is_dir():
            # 全量 HYG 原始/估算表只是构建输入，站点运行时不直接读取，避免发布 12 MB 冗余数据
            shutil.copytree(src, site_dir / sub,
            ignore=shutil.ignore_patterns("catalog-hyg.json",
                                          "catalog-hyg-estimated.json",
                                          "sky-intros.json"))
    for static_file in ("_headers", "_redirects"):
        src_file = docs_dir / static_file
        if src_file.exists():
            shutil.copy2(src_file, site_dir / static_file)
    for rel, content in outputs.items():
        dest = root / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8")
    print(f"已生成纯静态站点：{len(pages)} 个页面（总览 / 对比 / 数据集 / 404）"
          f" + {len(detail_manifest['files'])} 个弹窗详情片段（按需加载）"
          f" + {len(card_index)} 张卡片 / {len(card_chunks)} 个分片"
          f" + search-index.json / sitemap.xml")
    return 0


if __name__ == "__main__":
    sys.exit(main())
