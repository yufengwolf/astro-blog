#!/usr/bin/env python3
"""build_sky_groups.py — 生成总览筛选用的「星座 / 二十八宿」归属表 docs/data/sky-groups.json。

星座（IAU 88）：
  - 中文名与英文名来自 Stellarium skycultures/modern_iau 的权威对照（与 astro-solar-3d 88 座一致）。
  - 恒星按 HYG v3.7 的 con（三字母缩写）归属；精档非星天体按 astro.json 的 constellation 字段。
  - 行星 / 卫星 / 可观测宇宙等无天球坐标的天体不入任何星座（筛选「无归属」）。

二十八宿（28）：
  - 主星官成员：Stellarium skycultures/chinese 318 星官中的 28 宿本宿星官 HIP 连线成员
    （「星宿」在 Stellarium 里 native 为空，按 en='Star' / pinyin='Xing Xiu' 识别）。
  - 附座成员：Stellarium 星官名中带「(附X宿)」/「(X宿)」的星官 HIP（如「伐 (附参宿)」）。
  - 通行中文名成员：站内 proper_zh.json / asterism_zh.json 中以「X宿」开头的星（含增星，如「参宿增一」）。
  - 精档恒星按中文名精确对应（如「参宿四」→ betelgeuse），其余按 HIP 精确对应 hip_<HIP>。
  - 觜宿口径：采用通行中文星名（λ Ori HIP 26207 = 觜宿一、φ1 Ori HIP 26176 = 觜宿二）；
    NADC 石氏星经以西南星 φ1 Ori 为距星，见 xiu28.json 备注。

用法：python scripts/build_sky_groups.py [--check]
"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "docs" / "data"
OUT = DATA / "sky-groups.json"

sys.path.insert(0, str(ROOT / "scripts"))
from import_hyg import CON_ZH  # noqa: E402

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

XIU_ORDER = list("角亢氐房心尾箕斗牛女虚危室壁奎娄胃昴毕觜参井鬼柳星张翼轸")
SISHU = {
    **{x: "东方苍龙" for x in "角亢氐房心尾箕"},
    **{x: "北方玄武" for x in "斗牛女虚危室壁"},
    **{x: "西方白虎" for x in "奎娄胃昴毕觜参"},
    **{x: "南方朱雀" for x in "井鬼柳星张翼轸"},
}
SISHU_EN = {
    "东方苍龙": "Azure Dragon of the East", "北方玄武": "Black Tortoise of the North",
    "西方白虎": "White Tiger of the West", "南方朱雀": "Vermilion Bird of the South",
}


def load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def build():
    assert len(CONSTELLATIONS) == 88
    assert set(CONSTELLATIONS) <= set(CON_ZH), (
        "CON_ZH 缺少 IAU 88 缩写", set(CONSTELLATIONS) - set(CON_ZH))
    # CON_ZH 另含 Scu（盾牌座旧缩写），HYG 统一用 Sct。

    ast = load("stellarium_chinese_asterisms.json")["asterisms"]
    xiu28 = {r["xiu"]: r for r in load("xiu28.json")["xiu"]}
    pz_hip = load("proper_zh.json").get("hip", {})
    az = load("asterism_zh.json").get("stars", {})
    hyg = load("catalog-hyg-estimated.json")["stars"]
    astro = load("astro.json")["objects"]

    hyg_hips = {int(s["hip"]) for s in hyg if s.get("hip") is not None}
    catalog_ids = {f"hip_{h}" for h in hyg_hips}
    featured_by_name = {
        o["name"]: o["id"] for o in astro
        if o.get("category") in ("star", "star_system") and o.get("name")
    }
    all_ids = {o["id"] for o in astro} | catalog_ids

    # 1) Stellarium 28 宿主星官 + 附座（括号标注「(附X宿)」/「(X宿)」）
    main_hips = {x: set() for x in XIU_ORDER}
    attach_hips = {x: set() for x in XIU_ORDER}
    en_by_xiu, py_by_xiu = {}, {}
    xing = next((r for r in ast if r.get("en") == "Star" and r.get("pinyin") == "Xing Xiu"), None)
    for r in ast:
        zh = r.get("zh") or ""
        if zh == "星宿" or r is xing:
            main_hips["星"].update(r.get("hips") or [])
            en_by_xiu["星"] = r.get("en") or "Star"
            py_by_xiu["星"] = r.get("pinyin") or "Xīng Xiù"
            continue
        for x in XIU_ORDER:
            if zh == x + "宿":
                main_hips[x].update(r.get("hips") or [])
                en_by_xiu[x] = r.get("en") or ""
                py_by_xiu[x] = r.get("pinyin") or ""
                break
            m = re.search(r"[（(](?:附)?(" + "".join(XIU_ORDER) + r")宿[）)]", zh)
            if m:
                attach_hips[m.group(1)].update(r.get("hips") or [])

    # 2) 站内通行中文名「X宿…」→ 精确 HIP / 精档中文名
    name_hips = {x: set() for x in XIU_ORDER}
    name_ids = {x: set() for x in XIU_ORDER}
    for hip_s, val in pz_hip.items():
        n = val if isinstance(val, str) else (val or {}).get("name", "")
        for x in XIU_ORDER:
            if n.startswith(x + "宿"):
                try:
                    name_hips[x].add(int(hip_s))
                except ValueError:
                    pass
                break
    for hip_s, val in az.items():
        n = (val or {}).get("name", "")
        for x in XIU_ORDER:
            if n.startswith(x + "宿"):
                try:
                    name_hips[x].add(int(hip_s))
                except ValueError:
                    pass
                break
    for n, oid in featured_by_name.items():
        for x in XIU_ORDER:
            if n.startswith(x + "宿"):
                name_ids[x].add(oid)
                break

    rows = []
    for order, x in enumerate(XIU_ORDER, 1):
        xr = xiu28.get(x, {})
        hips = sorted(main_hips[x] | attach_hips[x] | name_hips[x])
        ids = {f"hip_{h}" for h in hips} | name_ids[x]
        ids &= all_ids
        rows.append({
            "order": order,
            "key": x,
            "zh": x + "宿",
            "en": en_by_xiu.get(x) or (xr.get("xiu_en") or ""),
            "pinyin": py_by_xiu.get(x) or xr.get("pinyin") or "",
            "sishu": SISHU[x],
            "sishu_en": SISHU_EN[SISHU[x]],
            "determinative_hip": xr.get("determinative", {}).get("hip"),
            "hips": hips,
            "star_ids": sorted(ids),
            "count": len(ids),
        })

    constellations = [
        {"abbr": abbr, "zh": CONSTELLATIONS[abbr][0], "en": CONSTELLATIONS[abbr][1]}
        for abbr in sorted(CONSTELLATIONS, key=lambda a: CONSTELLATIONS[a][0])
    ]
    return {
        "meta": {
            "title": "总览筛选分组：IAU 88 星座 / 中国传统二十八宿",
            "version": "2.14",
            "constellation_source": "IAU 88 星座（Stellarium skycultures/modern_iau 中英对照）；"
                                    "恒星按 HYG v3.7 con 归属，精档非星天体按 constellation 字段；"
                                    "无天球坐标天体（行星/卫星/深空/结构等）为「无归属」。",
            "xiu_source": "Stellarium skycultures/chinese 318 星官（28 宿主星官 + 附座）∪ "
                          "站内 proper_zh.json / asterism_zh.json 中「X宿」前缀中文名（含增星）；"
                          "按 HIP 精确对应 hip_<HIP>，精档星按中文名精确对应。",
            "zui_note": "觜宿采用通行中文星名口径：λ Ori (HIP 26207) = 觜宿一、"
                        "φ1 Ori (HIP 26176) = 觜宿二；NADC 石氏星经以西南星 φ1 Ori 为距星，见 xiu28.json。",
            "license": "Stellarium CC BY-SA；NADC CC BY 4.0；HYG CC BY-SA 4.0",
        },
        "constellations": constellations,
        "xiu": rows,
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
    print(f"OK  {OUT.name}：88 星座 / {len(payload['xiu'])} 宿 / "
          f"星宿成员 {sum(r['count'] for r in payload['xiu'])} 条")


if __name__ == "__main__":
    main()
