#!/usr/bin/env python3
"""build_sky_groups.py — 生成总览筛选「星座 / 中国古天区 / 中国星官」归属表。

分三层，互不混淆（见 chinese_sky_regions.py 来源说明）：
  1. IAU 88 星座：全覆盖天球。恒星按 HYG v3.7 con 归属，精档非星天体按 constellation 字段，
     无天球坐标者（行星/卫星/深空/结构等）为「无归属」。
  2. 中国古天区 31 区 = 三垣（紫微垣/太微垣/天市垣）+ 二十八宿。
     星官按《步天歌》/《仪象考成》归区（维基《中西星名對照表》权威清单），
     恒星经所属星官继承古天区；星系、星云、大尺度结构等不入古天区，归「无归属」。
     近南极 23 星官为明代后期据欧洲星表补，单列 near_south_pole，不混入 31 区。
  3. 中国星官 318 座：Stellarium skycultures/chinese 权威连线顶点 + 全量中文星名表
     （d3-celestial starnames.cn.json 3056 条 ∪ Stellarium star_names.zh_CN.fab 3230 条）
     按 HIP 精确补员；同名星官带天区限定（如「柱 (角宿)」「柱 (毕宿)」）消歧。

用法：python scripts/build_sky_groups.py [--check]
"""
import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "docs" / "data"
OUT = DATA / "sky-groups.json"

sys.path.insert(0, str(ROOT / "scripts"))
from import_hyg import CON_ZH  # noqa: E402
from chinese_sky_regions import (  # noqa: E402
    REGION_LIST, SISHU_EN, asterisms_by_region, base_name, simp,
)

# IAU 88 星座：abbr → [中文名, 英文名]（Stellarium skycultures/modern_iau）
CONSTELLATIONS = {
    "And": ["仙女座", "Andromeda"], "Ant": ["唧筒座", "Antlia"], "Aps": ["天燕座", "Apus"],
    "Aql": ["天鹰座", "Aquila"], "Aqr": ["宝瓶座", "Aquarius"], "Ara": ["天坛座", "Ara"],
    "Ari": ["白羊座", "Aries"], "Aur": ["御夫座", "Auriga"], "Boo": ["牧夫座", "Boötes"],
    "Cae": ["雕具座", "Caelum"], "Cam": ["鹿豹座", "Camelopardalis"], "Cap": ["摩羯座", "Capricornus"],
    "Car": ["船底座", "Carina"], "Cas": ["仙后座", "Cassiopeia"], "Cen": ["半人马座", "Centaurus"],
    "Cep": ["仙王座", "Cepheus"], "Cet": ["鲸鱼座", "Cetus"], "Cha": ["蝘蜓座", "Chamaeleon"],
    "Cir": ["圆规座", "Circinus"], "CMa": ["大犬座", "Canis Major"], "CMi": ["小犬座", "Canis Minor"],
    "Cnc": ["巨蟹座", "Cancer"], "Col": ["天鸽座", "Columba"], "Com": ["后发座", "Coma Berenices"],
    "CrA": ["南冕座", "Corona Australis"], "CrB": ["北冕座", "Corona Borealis"],
    "Crt": ["巨爵座", "Crater"], "Cru": ["南十字座", "Crux"], "Crv": ["乌鸦座", "Corvus"],
    "CVn": ["猎犬座", "Canes Venatici"], "Cyg": ["天鹅座", "Cygnus"], "Del": ["海豚座", "Delphinus"],
    "Dor": ["剑鱼座", "Dorado"], "Dra": ["天龙座", "Draco"], "Equ": ["小马座", "Equuleus"],
    "Eri": ["波江座", "Eridanus"], "For": ["天炉座", "Fornax"], "Gem": ["双子座", "Gemini"],
    "Gru": ["天鹤座", "Grus"], "Her": ["武仙座", "Hercules"], "Hor": ["时钟座", "Horologium"],
    "Hya": ["长蛇座", "Hydra"], "Hyi": ["水蛇座", "Hydrus"], "Ind": ["印第安座", "Indus"],
    "Lac": ["蝎虎座", "Lacerta"], "Leo": ["狮子座", "Leo"], "Lep": ["天兔座", "Lepus"],
    "Lib": ["天秤座", "Libra"], "LMi": ["小狮座", "Leo Minor"], "Lup": ["豺狼座", "Lupus"],
    "Lyn": ["天猫座", "Lynx"], "Lyr": ["天琴座", "Lyra"], "Men": ["山案座", "Mensa"],
    "Mic": ["显微镜座", "Microscopium"], "Mon": ["麒麟座", "Monoceros"], "Mus": ["苍蝇座", "Musca"],
    "Nor": ["矩尺座", "Norma"], "Oct": ["南极座", "Octans"], "Oph": ["蛇夫座", "Ophiuchus"],
    "Ori": ["猎户座", "Orion"], "Pav": ["孔雀座", "Pavo"], "Peg": ["飞马座", "Pegasus"],
    "Per": ["英仙座", "Perseus"], "Phe": ["凤凰座", "Phoenix"], "Pic": ["绘架座", "Pictor"],
    "PsA": ["南鱼座", "Piscis Austrinus"], "Psc": ["双鱼座", "Pisces"], "Pup": ["船尾座", "Puppis"],
    "Pyx": ["罗盘座", "Pyxis"], "Ret": ["网罟座", "Reticulum"], "Scl": ["玉夫座", "Sculptor"],
    "Sco": ["天蝎座", "Scorpius"], "Sct": ["盾牌座", "Scutum"], "Ser": ["巨蛇座", "Serpens"],
    "Sex": ["六分仪座", "Sextans"], "Sge": ["天箭座", "Sagitta"], "Sgr": ["人马座", "Sagittarius"],
    "Tau": ["金牛座", "Taurus"], "Tel": ["望远镜座", "Telescopium"],
    "TrA": ["南三角座", "Triangulum Australe"], "Tri": ["三角座", "Triangulum"],
    "Tuc": ["杜鹃座", "Tucana"], "UMa": ["大熊座", "Ursa Major"], "UMi": ["小熊座", "Ursa Minor"],
    "Vel": ["船帆座", "Vela"], "Vir": ["室女座", "Virgo"], "Vol": ["飞鱼座", "Volans"],
    "Vul": ["狐狸座", "Vulpecula"],
}
XIU_ORDER = [r["key"] for r in REGION_LIST if r["group"] != "三垣"]
REGION_KEYS = {r["key"] for r in REGION_LIST}
XIU_CHARS = "".join(XIU_ORDER)
WIKI = asterisms_by_region()

# 同名星官跨区冲突时，按成员 HIP 的天区位置核定归属
# （「魏/赵/周/秦/楚/郑/晋/燕/韩/齐」既见天市垣列国，又见女宿十二国）
CONFLICT_REGION = {
    "魏": "天市垣", "赵": "天市垣", "周": "天市垣", "秦": "天市垣", "楚": "天市垣",
    "郑": "天市垣", "晋": "天市垣", "燕": "天市垣", "韩": "天市垣", "齐": "天市垣",
    "宋": "天市垣", "中山": "天市垣", "九河": "天市垣", "吴越": "天市垣", "东海": "天市垣",
    "南海": "天市垣", "河中": "天市垣", "河间": "天市垣", "徐": "天市垣",
    "巴": "天市垣", "蜀": "天市垣", "梁": "天市垣", "代": "女",
    "斗": "天市垣", "土司空": "奎",
    "三公": None,  # 由 Stellarium 括注 (太微垣)/(紫微垣) 消歧
    "从官": None,  # 由 Stellarium 括注 (太微垣)/(房宿) 消歧
    "天田": None,  # 由 Stellarium 括注 (角宿)/(牛宿) 消歧
    "杵": None,    # 由 Stellarium 括注 (箕宿)/(危宿) 消歧
    "柱": None,    # 由 Stellarium 括注 (角宿)/(毕宿) 消歧
}
# 无括注且跨区同名的星官，按成员 HIP 所在实际星座/赤经核定（逐座核校）
ID_REGION = {
    "CON chinese 067": "天市垣",  # 斗（Dipper for Liquids，Her/Oph，天市垣量器）
    "CON chinese 104": "鬼",      # 积尸（HIP 42673，鬼宿积尸气）
    "CON chinese 105": "胃",      # 积尸（HIP 13879 Per，胃宿）
    "CON chinese 106": "胃",      # 积水（HIP 19167 Per，胃宿）
    "CON chinese 115": "井",      # 积水（HIP 35710 Aur，井宿）
    "CON chinese 260": "奎",      # 土司空（HIP 3419 β Cet，奎宿）
    "CON chinese 269": "井",      # 五诸侯（Gem，井宿）
    "CON chinese 270": "太微垣",  # 五诸侯（Com，太微垣）
    "CON chinese 292": "紫微垣",  # 御女（Dra，紫微垣）
}


def load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def tag_of(zh):
    m = re.search(r"[（(]([^）)]+)[）)]", zh or "")
    return m.group(1) if m else ""


def region_of_stellarium(zh, aid=None):
    """Stellarium 星官中文名 → 31 古天区 key / 'near_south_pole'。"""
    if aid in ID_REGION:
        return ID_REGION[aid]
    core, tag = base_name(zh), tag_of(zh)
    # 1) Stellarium 自带括注优先（权威消歧）
    m = re.search(r"(?:附)?([" + XIU_CHARS + r"])宿", tag)
    if m:
        return m.group(1)
    for y in ("紫微垣", "太微垣", "天市垣"):
        if y in tag:
            return y
    if tag.startswith("附"):
        tag_core = tag[1:]
        tag_cands = {k for k, names in WIKI.items() if tag_core in names}
        if len(tag_cands) == 1:
            return next(iter(tag_cands))
    # 2) 本宿主星官（角宿、井宿…）
    if core.endswith("宿") and core[:-1] in XIU_ORDER:
        return core[:-1]
    # 3) 维基清单：左/右垣附座、各宿附属星官、近南极
    candidates = {k for k, names in WIKI.items() if core in names}
    if len(candidates) == 1:
        return next(iter(candidates))
    if len(candidates) > 1:
        if core in CONFLICT_REGION and CONFLICT_REGION[core]:
            return CONFLICT_REGION[core]
        raise ValueError(f"星官 {zh!r} 跨区冲突 {sorted(candidates)}，需补 CONFLICT_REGION")
    # 4) 维基记作单字（如「角」）而 Stellarium 记作「角宿」
    if core + "宿" in XIU_ORDER:
        return core + "宿"
    raise ValueError(f"星官 {zh!r} 无法归入 31 古天区或近南极")


def build():
    assert len(CONSTELLATIONS) == 88
    assert set(CONSTELLATIONS) <= set(CON_ZH), (
        "CON_ZH 缺少 IAU 88 缩写", set(CONSTELLATIONS) - set(CON_ZH))

    ast = load("stellarium_chinese_asterisms.json")["asterisms"]
    xiu28 = {r["xiu"]: r for r in load("xiu28.json")["xiu"]}
    az = load("asterism_zh.json").get("stars", {})
    pz_hip = load("proper_zh.json").get("hip", {})
    hyg = load("catalog-hyg-estimated.json")["stars"]
    astro = load("astro.json")["objects"]

    hyg_hips = {int(s["hip"]) for s in hyg if s.get("hip") is not None}
    catalog_ids = {f"hip_{h}" for h in hyg_hips}
    featured_by_name = {
        o["name"]: o["id"] for o in astro
        if o.get("category") in ("star", "star_system") and o.get("name")
    }
    all_ids = {o["id"] for o in astro} | catalog_ids

    # --- 1) 318 星官 → 31 古天区（+ 近南极）---
    asterisms = []
    core_count = defaultdict(int)
    for r in ast:
        zh = (r.get("zh") or "").strip()
        if not zh:
            continue
        core, tag = base_name(zh), tag_of(zh)
        region = region_of_stellarium(zh, r["id"])
        core_count[core] += 1
        asterisms.append({
            "id": r["id"], "zh": zh, "core": core, "attach": tag,
            "en": r.get("en") or "", "pinyin": r.get("pinyin") or "",
            "region": region,
            "hips": sorted(set(r.get("hips") or [])),
        })

    # 同名星官显示名加天区限定；Stellarium 已有括注者保留原样
    for a in asterisms:
        a["display"] = a["zh"] if (a["attach"] or core_count[a["core"]] == 1) \
            else f'{a["core"]} ({a["region"]})'

    # --- 2) 从全量 asterism_zh / proper_zh 精确补充中文星名的 HIP ---
    # 优先用 asterism_zh.json 的「asterism + bracket/section」定位 318 星官；
    # 同名星官（柱、三公、积尸等）靠括注/天区消歧，不按裸名盲配；
    # 最后对 proper_zh 等无星官元数据的条目用「星官名+序号/增N」正则兜底。
    unique_core = {c for c, n in core_count.items() if n == 1}
    ast_by_core = defaultdict(list)
    for a in asterisms:
        ast_by_core[a["core"]].append(a)
    unique_ast_by_core = {c: g for c, g in ast_by_core.items() if len(g) == 1}

    def resolve_asterism(core, tag):
        cands = ast_by_core.get(core, [])
        if not cands:
            return None
        if tag:
            tk = tag[:-1] if tag.endswith("宿") else tag
            for a in cands:
                atag = tag_of(a["zh"])
                ak = atag[:-1] if atag.endswith("宿") else atag
                if atag == tag or ak == tk or a["region"] == tk:
                    return a
            return None
        return cands[0] if len(cands) == 1 else None

    for hip_s, val in az.items():
        try:
            hip = int(hip_s)
        except ValueError:
            continue
        val = val or {}
        core = (val.get("asterism") or "").strip()
        tag = (val.get("bracket") or "").strip()
        m = re.search(r"[（(\[]([^）)\]]+)[）)\]]", core)
        if m:
            tag = tag or m.group(1)
            core = core[:m.start()].strip()
        a = resolve_asterism(core, tag)
        if a is not None:
            a["hips"].append(hip)
            continue
        n = val.get("name", "")
        for c, group in unique_ast_by_core.items():
            if re.fullmatch(re.escape(c) + r"(?:[一二三四五六七八九十百]+|增[一二三四五六七八九十百]+)", n):
                group[0]["hips"].append(hip)
                break

    for hip_s, val in pz_hip.items():
        try:
            hip = int(hip_s)
        except ValueError:
            continue
        n = val if isinstance(val, str) else (val or {}).get("name", "")
        if not n:
            continue
        for c, group in unique_ast_by_core.items():
            if re.fullmatch(re.escape(c) + r"(?:[一二三四五六七八九十百]+|增[一二三四五六七八九十百]+)", n):
                group[0]["hips"].append(hip)
                break
    for a in asterisms:
        a["hips"] = sorted(set(a["hips"]))

    # --- 3) 星官成员 ID（HIP 精确 + 精档中文名精确）---
    asterism_hip_map = defaultdict(set)
    for a in asterisms:
        for h in a["hips"]:
            asterism_hip_map[h].add(a["id"])

    zh_to_asterism = defaultdict(set)
    for a in asterisms:
        if a["core"] in unique_core:
            zh_to_asterism[a["core"]].add(a["id"])
    for a in asterisms:
        a["star_ids"] = sorted({f"hip_{h}" for h in a["hips"]} & catalog_ids)
        a["count"] = len(a["star_ids"])

    # 精档恒星按中文名解析为星官成员
    obj_asterism = defaultdict(set)
    for o in astro:
        oid, name = o["id"], (o.get("name") or "")
        if o.get("hip") is not None:
            for aid in asterism_hip_map.get(int(o["hip"]), ()):
                obj_asterism[oid].add(aid)
        for core, aids in zh_to_asterism.items():
            if len(aids) == 1 and re.fullmatch(
                re.escape(core) + r"(?:[一二三四五六七八九十百]+|增[一二三四五六七八九十百]+)?", name
            ):
                obj_asterism[oid].update(aids)
    for a in asterisms:
        extra = {oid for oid, aids in obj_asterism.items() if a["id"] in aids}
        a["star_ids"] = sorted(set(a["star_ids"]) | extra)
        a["count"] = len(a["star_ids"])

    # --- 4) 31 古天区聚合（恒星经所属星官继承）---
    region_of_asterism = {a["id"]: a["region"] for a in asterisms}
    region_asterisms = defaultdict(list)
    region_star_ids = defaultdict(set)
    region_hips = defaultdict(set)
    for a in asterisms:
        reg = a["region"]
        if reg not in REGION_KEYS:
            continue
        region_asterisms[reg].append(a["id"])
        region_star_ids[reg].update(a["star_ids"])
    for h, aids in asterism_hip_map.items():
        for aid in aids:
            reg = region_of_asterism[aid]
            if reg in REGION_KEYS:
                region_hips[reg].add(h)

    # 精档按中文名兜底（如「参宿四」「角宿一」未被 Stellarium 连线覆盖者）
    for o in astro:
        oid, name, hip = o["id"], (o.get("name") or ""), o.get("hip")
        if oid in featured_by_name and o.get("category") in ("star", "star_system"):
            pass
        for x in XIU_ORDER:
            if name.startswith(x + "宿"):
                region_star_ids[x].add(oid)
                break
        if hip is not None and not obj_asterism.get(oid):
            for reg, hips in region_hips.items():
                if int(hip) in hips:
                    region_star_ids[reg].add(oid)
                    break

    rows = []
    for order, r in enumerate(REGION_LIST, 1):
        key = r["key"]
        xr = xiu28.get(key, {})
        rows.append({
            "order": order,
            "key": key,
            "zh": key if key.endswith("垣") else key + "宿",
            "en": r["en"] or xr.get("xiu_en") or "",
            "pinyin": r["pinyin"] or xr.get("pinyin") or "",
            "group": r["group"],
            "sishu": r["sishu"],
            "sishu_en": SISHU_EN[r["sishu"]],
            "determinative_hip": xr.get("determinative", {}).get("hip"),
            "asterisms": sorted(region_asterisms[key]),
            "hips": sorted(region_hips[key]),
            "star_ids": sorted(region_star_ids[key] & all_ids),
            "count": len(region_star_ids[key] & all_ids),
        })

    hip_region = {}
    hip_asterism = {}
    for h, aids in asterism_hip_map.items():
        regs = {region_of_asterism[aid] for aid in aids if region_of_asterism[aid] in REGION_KEYS}
        if len(regs) == 1:
            hip_region[str(h)] = next(iter(regs))
        if aids:
            hip_asterism[str(h)] = sorted(aids)[0]
    obj_region = {}
    obj_asterism_out = {}
    for oid, aids in obj_asterism.items():
        if aids:
            obj_asterism_out[oid] = sorted(aids)[0]
            regs = {region_of_asterism[aid] for aid in aids if region_of_asterism[aid] in REGION_KEYS}
            if len(regs) == 1:
                obj_region[oid] = next(iter(regs))
    for reg in rows:
        for oid in reg["star_ids"]:
            obj_region.setdefault(oid, reg["key"])

    ast_out = [
        {
            "id": a["id"], "zh": a["zh"], "display": a["display"],
            "core": a["core"], "attach": a["attach"],
            "en": a["en"], "pinyin": a["pinyin"], "region": a["region"],
            "hips": a["hips"], "star_ids": a["star_ids"], "count": a["count"],
        }
        for a in asterisms
    ]

    constellations = [
        {"abbr": abbr, "zh": CONSTELLATIONS[abbr][0], "en": CONSTELLATIONS[abbr][1]}
        for abbr in sorted(CONSTELLATIONS, key=lambda a: CONSTELLATIONS[a][0])
    ]
    return {
        "meta": {
            "title": "总览筛选分组：IAU 88 星座 / 中国传统 31 古天区（三垣 + 二十八宿）/ 318 星官",
            "version": "2.16",
            "constellation_source": "IAU 88 星座（Stellarium skycultures/modern_iau 中英对照）；"
                                    "恒星按 HYG v3.7 con 归属，精档非星天体按 constellation 字段；"
                                    "无天球坐标天体（行星/卫星/深空/结构等）为「无归属」。",
            "region_source": "中文维基百科《中西星名對照表》（丹元子《步天歌》283 星官 / "
                             "《仪象考成》星数与香港太空馆英译）；三垣 + 二十八宿共 31 大区，"
                             "恒星经所属星官继承古天区；星系、星云、大尺度结构不入古天区。",
            "asterism_source": "Stellarium skycultures/chinese 318 星官连线（CC BY-SA）∪ "
                               "d3-celestial starnames.cn.json（3056 条）∪ Stellarium star_names.zh_CN.fab"
                               "（3230 条，按四象/三垣与星官分组）∪ 站内 proper_zh.json，均按 HIP 精确补员；"
                               "同名星官以 d3 括注与 Stellarium 星官分组消歧，带天区限定显示"
                               "（如「柱 (角宿)」「柱 (毕宿)」）。",
            "near_south_pole_note": "近南极 23 星官见于《仪象考成续编》，为明代后期据欧洲星表补入，"
                                    "不属于传统三垣二十八宿 31 大区，单列于 near_south_pole。",
            "zui_note": "觜宿采用通行中文星名口径：λ Ori (HIP 26207) = 觜宿一、"
                        "φ1 Ori (HIP 26176) = 觜宿二；NADC 石氏星经以西南星 φ1 Ori 为距星，见 xiu28.json。",
            "license": "Stellarium CC BY-SA；NADC CC BY 4.0；HYG CC BY-SA 4.0；维基 CC BY-SA",
        },
        "constellations": constellations,
        "xiu": rows,          # 兼容旧字段名，语义已升级为 31 古天区
        "regions": rows,
        "asterisms": ast_out,
        "near_south_pole": {
            "zh": "近南极星区", "en": "Southern Circumpolar Region",
            "asterisms": [a["id"] for a in ast_out if a["region"] == "near_south_pole"],
        },
        "hip_region": hip_region,
        "hip_asterism": hip_asterism,
        "obj_region": obj_region,
        "obj_asterism": obj_asterism_out,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    payload = build()
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    if args.check:
        old = OUT.read_text(encoding="utf-8") if OUT.exists() else ""
        if old != text:
            raise SystemExit("sky-groups.json 不同步，请运行 python scripts/build_sky_groups.py")
        print("OK  sky-groups.json 同步")
        return
    OUT.write_text(text, encoding="utf-8")
    print(f"OK  {OUT.name}：88 星座 / {len(payload['regions'])} 古天区 / "
          f"{len(payload['asterisms'])} 星官 / 古天区成员 "
          f"{sum(r['count'] for r in payload['regions'])} 条 / "
          f"近南极 {len(payload['near_south_pole']['asterisms'])} 座")


if __name__ == "__main__":
    main()
