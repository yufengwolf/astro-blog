#!/usr/bin/env python3
"""gen_sky_intros.py — 用本地豆包 OpenAI 兼容 API 生成星官 / 古天区 / 西方星座双语简介。

输出 docs/data/sky-intros.json（静态固化，站点运行时不依赖 API）：
  {
    "meta": {...},
    "asterisms": {"<星官 id>": {"zh": "...", "en": "..."}},
    "regions":   {"<古天区 key>": {"zh": "...", "en": "..."}},
    "constellations": {"<IAU abbr>": {"zh": "...", "en": "..."}}
  }

用法：
  python scripts/gen_sky_intros.py              # 增量生成（已有条目跳过）
  python scripts/gen_sky_intros.py --force      # 全量重生成
  python scripts/gen_sky_intros.py --limit 12   # 只生成前 12 条（试跑）
"""
import argparse
import json
import os
import re
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "docs" / "data"
OUT = DATA / "sky-intros.json"
SG = json.loads((DATA / "sky-groups.json").read_text(encoding="utf-8"))

API = os.environ.get("ASTRO_LLM_BASE", "http://127.0.0.1:9090/v1")
MODEL = os.environ.get("ASTRO_LLM_MODEL", "doubao-2.1-turbo")
BATCH = 20

SYSTEM = (
    "你是中国古代天文史与西方星座文化专家，为天文图鉴撰写简洁、准确、可核查的背景简介。"
    "只输出严格 JSON 数组，不要 markdown 代码块或额外说明。"
    "每条中文 60–95 字，英文为对应自然译文 45–75 词。"
    "只写名称含义、历史来源、天区位置、文化或神话背景；"
    "严禁编造具体恒星的星等、距离、直径、质量、光谱型、物理参数或无法核实的典故。"
    "不确定历史细节时采用最稳妥的通识表述。"
)
USER_PREFIX = (
    "请为下列条目各写一段简介，保持数组顺序与 key 完全一致。"
    "每项输出 {\"type\": \"<原 type>\", \"key\": \"<原 key>\", \"zh\": \"...\", \"en\": \"...\"}。\n"
)


def build_tasks():
    tasks = []
    for a in SG["asterisms"]:
        tasks.append({
            "type": "asterisms", "key": a["id"],
            "hint": f"中国星官「{a['display']}」，所属古天区「{SG['regions'] and next((r['zh'] for r in SG['regions'] if r['key'] == a['region']), a['region'])}」，"
                    f"英文名 {a['en'] or '—'}，成员星 {a['count']} 颗（含增星）。"
                    f"简介须说明该星官的名称含义/职官或事物象征、所在天区及文化背景；"
                    f"若与另一同名的星官易混，请点明其所属天区。",
        })
    for r in SG["regions"]:
        det = f"，距星 {r['determinative_hip']}" if r.get("determinative_hip") else ""
        tasks.append({
            "type": "regions", "key": r["key"],
            "hint": f"中国传统古天区「{r['zh']}」（{r['en']}），四象/分组「{r['sishu']}」，"
                    f"下辖星官 {len(r['asterisms'])} 座、成员星 {r['count']} 颗{det}。"
                    f"简介须说明该天区在传统星象体系中的位置与象征、与三垣或二十八宿的关系。",
        })
    for c in SG["constellations"]:
        tasks.append({
            "type": "constellations", "key": c["abbr"],
            "hint": f"IAU 现代八十八星座之一「{c['zh']}」（{c['en']}，{c['abbr']}）。"
                    f"简介须用中文说明它在天球的大致位置（北天/南天/黄道附近等）、"
                    f"名称由来或古希腊神话背景、以及最易辨识的形态或显著天体（不写具体数值）。",
        })
    return tasks


def call_api(items):
    body = json.dumps({
        "model": MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": USER_PREFIX + json.dumps(items, ensure_ascii=False)},
        ],
        "temperature": 0.3,
        "max_tokens": 8000,
    }, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        f"{API}/chat/completions", data=body,
        headers={"Content-Type": "application/json", "Authorization": "Bearer local"},
    )
    with urllib.request.urlopen(req, timeout=120) as r:
        payload = json.loads(r.read().decode("utf-8"))
    text = payload["choices"][0]["message"]["content"].strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text).strip()
    start, end = text.find("["), text.rfind("]")
    if start < 0 or end < 0:
        raise ValueError(f"非 JSON 响应：{text[:200]}")
    return json.loads(text[start:end + 1])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    out = {"meta": {
        "generator": "scripts/gen_sky_intros.py",
        "model": MODEL,
        "source": "本地豆包 OpenAI 兼容 API（静态固化，站点运行时不调用）",
        "policy": "星官/古天区/星座文化通识简介；不含具体恒星物理参数",
    }, "asterisms": {}, "regions": {}, "constellations": {}}
    if OUT.exists() and not args.force:
        out.update(json.loads(OUT.read_text(encoding="utf-8")))
    done = {k: set(out[k]) for k in ("asterisms", "regions", "constellations")}

    tasks = build_tasks()
    if not args.force:
        tasks = [t for t in tasks if t["key"] not in done[t["type"]]]
    if args.limit:
        tasks = tasks[:args.limit]
    print(f"待生成 {len(tasks)} 条（批次 {BATCH}）", flush=True)

    ok = fail = 0
    for i in range(0, len(tasks), BATCH):
        chunk = tasks[i:i + BATCH]
        for attempt in range(3):
            try:
                res = call_api(chunk)
                got = {(r.get("type"), r.get("key")): r for r in res
                       if isinstance(r, dict) and r.get("zh") and r.get("en")}
                missing = [t for t in chunk if (t["type"], t["key"]) not in got]
                if missing:
                    raise ValueError(f"缺 {len(missing)} 条：{[t['key'] for t in missing]}")
                break
            except Exception as e:
                print(f"RETRY {attempt + 1}/3 批次 {i // BATCH + 1}: {e}", flush=True)
                time.sleep(2)
        else:
            fail += len(chunk)
            continue
        for t in chunk:
            r = got[(t["type"], t["key"])]
            out[t["type"]][t["key"]] = {"zh": r["zh"].strip(), "en": r["en"].strip()}
            ok += 1
        if (i // BATCH + 1) % 5 == 0 or i + BATCH >= len(tasks):
            OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(f"进度 {ok}/{len(tasks)} 已写入 {OUT.name}", flush=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"完成：成功 {ok}，失败 {fail}；总计 "
          f"{len(out['asterisms'])} 星官 / {len(out['regions'])} 古天区 / "
          f"{len(out['constellations'])} 星座")
    if fail:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
