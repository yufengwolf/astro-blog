#!/usr/bin/env python3
"""gen_ai_star_pool.py — 用豆包生成「AI 星体圆盘池 + AI 星空背景池」，供 8870 目录星排列组合。

不逐颗生图：按 9 光谱型 × 3 亮度/纹理档生成 27 张 AI 星体圆盘（透明正圆，600×600），
另生成 13 张 AI 深空星空背景（与既有 3 张合成 16 张），使无专属 AI 整卡图的恒星
也能从 27 × 16 = 432 种 AI 素材组合中稳定取用，消除程序化画图的单调感。

产物：
  docs/assets/catalog/ai/<tid>-a<0|1|2>.webp   (600×600 RGBA)
  docs/assets/backgrounds/sky-star-<d..p>.webp (960×1062 RGB)
幂等：已存在即跳过；--force 强制重制；--kind disks|backdrops|all。
"""
import argparse
import concurrent.futures
import io
import json
import sys
import time
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_star_images as bsi  # noqa: E402
from star_types import TYPE_DEFS  # noqa: E402

API = "http://127.0.0.1:9090/v1/images/generations"
MODEL = "doubao-image"
DISK_DIR = ROOT / "docs/assets/catalog/ai"
BG_DIR = ROOT / "docs/assets/backgrounds"
WORKERS = 6

CIRCLE_RULE = (
    "严格要求：画面中只有一个光滑的几何圆形圆盘，圆盘外边界必须绝对平滑完整，"
    "圆盘直径约占整个画面的75%，精确位于画面正中央；"
    "禁止任何火焰、日珥、耀斑、弧线、光晕外溢或任何延伸到圆形之外的不规则形状，圆形之外必须是纯黑；"
    "不要文字、不要标签、不要水印、不要任何其他物体。"
)

GLOW_RULE = (
    "严格要求：画面正中只有一个带柔和光晕的圆形恒星，恒星本体直径约占画面的45%，边缘清晰自然；"
    "本体外是平滑渐变、向内收拢的柔和辉光与克制的细星芒，光晕向外自然渐隐至纯黑；"
    "禁止火焰、日珥、弧形条带或延伸到画面边缘的不规则形状；纯黑背景，"
    "不要文字、不要标签、不要水印、不要任何其他物体。"
)

TIER_DESC = {
    0: "明亮高对比光球：细腻清晰的米粒/对流纹理，临边昏暗自然，表面层次丰富，辉光更明亮",
    1: "均衡光球：中等对比的对流斑块与微弱活动区，柔和临边昏暗，辉光适中",
    2: "安静光球：更细腻均匀的低对比表面纹理与较深的临边昏暗，辉光更克制",
}

BACKDROP_PROMPTS = [
    ("深邃藏蓝星野，细密微小星点与极淡银灰银河尘带，安静干净",
     "deep midnight-blue starfield with fine pinpoint stars and a faint silvery Milky Way dust band"),
    ("靛蓝与紫罗兰交融的淡薄星云丝，稀疏明亮恒星，层次通透",
     "indigo and violet nebula wisps with sparse bright foreground stars and airy depth"),
    ("冷青蓝星云雾气与密集细小星团，暗黑背景，克制的冷色调",
     "cold cyan-blue nebula haze with dense tiny star clusters on near-black background"),
    ("暗琥珀与铜金色银河尘埃斜贯画面，温暖暗调，细碎星点",
     "dark amber and copper galactic dust lane diagonally across the frame, warm subdued tones"),
    ("深紫罗兰暗星域，远处极淡的星系光斑与细密星尘",
     "deep violet dark star field with faint distant galaxy smudges and fine stardust"),
    ("青绿色微弱极光状星际气体，冷暗基底与均匀星点",
     "faint teal interstellar gas veil with cool dark base and evenly scattered stars"),
    ("银白星尘密集的银河核心方向星野，高对比但整体压暗",
     "dense silvery stardust toward the galactic center, high contrast yet overall dark"),
    ("玫瑰红与暗绯色极淡星云丝，点缀冷白星点，温柔暗调",
     "subtle rose and crimson nebula filaments with cool white star points, gentle dark tone"),
    ("深海军蓝纯净星野，少量淡蓝亮星与极细宇宙尘",
     "deep navy clean starfield with a few pale blue bright stars and ultra-fine cosmic dust"),
    ("墨蓝底色上的淡金疏散星团光晕与暗尘埃带",
     "ink-blue backdrop with faint golden open-cluster glow and dark dust lanes"),
    ("青紫双色薄雾交错，远近星点分层明显，空灵暗调",
     "interwoven teal and violet thin nebula mist with layered near/far star points"),
    ("暗灰蓝星际尘埃云剪影，背后透出密集微小星海",
     "dark slate-blue interstellar dust silhouettes against a dense sea of tiny stars"),
    ("深靛黑底色，淡紫与湖蓝极细星云脉络，干净留白多",
     "deep indigo-black base with ultra-fine violet and azure nebula veins and generous dark space"),
]

BG_COMMON = (
    "Vertical 3:4 deep space astrophotography backdrop, rich dark velvet cosmos, "
    "crisp scattered tiny stars, subtle layered nebula wisps and fine cosmic dust. "
    "No central planet, no large glowing sphere, no bright star occupying the center, "
    "no text, no watermark, no border, no frame, no horizon, no ground, no person."
)


def fetch(url, timeout=240):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return r.read()


def gen_raw(prompt):
    body = {"model": MODEL, "prompt": prompt, "size": "1024x1024",
            "n": 1, "response_format": "url"}
    for attempt in range(3):
        try:
            req = urllib.request.Request(
                API, data=json.dumps(body).encode("utf-8"),
                headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=240) as r:
                resp = json.loads(r.read().decode("utf-8"))
            url = (resp.get("data") or [{}])[0].get("url")
            if url:
                return fetch(url)
            raise RuntimeError("no image url")
        except Exception as e:
            if attempt == 2:
                raise
            time.sleep(2 + attempt * 3)
    raise RuntimeError("unreachable")


def glow_disk(raw_bytes):
    """带柔和光晕的 AI 星体 → 600×600 RGBA（本体 r≈150，光晕自然渐隐，黑底透明）。"""
    im = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
    a = np.asarray(im).astype(np.float32)
    H, W = a.shape[:2]
    a[int(H * 0.84):, int(W * 0.85):] = 0  # 去右下水印
    lum = a.max(axis=2)
    peak = float(np.percentile(lum, 99.9))
    if peak < 10:
        raise RuntimeError("AI 星体图过暗")
    ys, xs = np.nonzero(lum > peak * 0.72)
    cx, cy = float(xs.mean()), float(ys.mean())
    r_body = max(float(np.sqrt(len(xs) / np.pi)), 20.0)
    scale = 150.0 / r_body
    # 平移到中心并缩放
    shift = Image.new("RGB", (W, H), (0, 0, 0))
    neg = np.array([-(W / 2 - cx), -(H / 2 - cy)], dtype=np.float32)
    shift.paste(im, (int(round(neg[0])), int(round(neg[1]))))
    nw, nh = int(round(W * scale)), int(round(H * scale))
    scaled = shift.resize((nw, nh), Image.LANCZOS)
    canvas = Image.new("RGB", (600, 600), (0, 0, 0))
    canvas.paste(scaled, ((600 - nw) // 2, (600 - nh) // 2))
    rgb = np.asarray(canvas).astype(np.float32)
    lum = rgb.max(axis=2)
    yy, xx = np.mgrid[0:600, 0:600].astype(np.float32)
    r = np.sqrt((xx - 299.5) ** 2 + (yy - 299.5) ** 2)
    # 亮度映射为 alpha：光晕半透、本体不透明；边缘额外淡出避免方边
    alpha = np.clip((lum - 4.0) / 42.0, 0.0, 1.0) ** 0.85 * 255.0
    edge = np.clip((296.0 - r) / 32.0, 0.0, 1.0)
    edge = edge * edge * (3.0 - 2.0 * edge)
    alpha = np.clip(alpha * edge, 0, 255)
    rgb = np.where((alpha > 0)[..., None], rgb, 0)
    return np.dstack([rgb.astype(np.uint8), alpha.astype(np.uint8)])


def make_disk(job, force=False, style="disk"):
    tid, tier = job
    dst = DISK_DIR / ("%s-a%d.webp" % (tid, tier))
    if dst.exists() and not force:
        return ("skip", dst.name)
    rule = GLOW_RULE if style == "glow" else CIRCLE_RULE
    prompt = TYPE_DEFS[tid]["prompt"] + TIER_DESC[tier] + rule
    raw = gen_raw(prompt)
    if style == "glow":
        rgba = glow_disk(raw)
        Image.fromarray(rgba, "RGBA").save(dst, "WEBP", quality=88)
    else:
        tmp = DISK_DIR / ("_raw_%s_a%d.png" % (tid, tier))
        tmp.write_bytes(raw)
        try:
            rgb = bsi.cutout_rep(str(tmp))
            Image.fromarray(bsi.rgba_out(rgb), "RGBA").save(dst, "WEBP", quality=88)
        finally:
            tmp.unlink(missing_ok=True)
    return ("ok", dst.name)


def make_backdrop(job, force=False):
    idx, zh, en = job
    letters = "defghijklmnop"
    dst = BG_DIR / ("sky-star-%s.webp" % letters[idx])
    if dst.exists() and not force:
        return ("skip", dst.name)
    raw = gen_raw("%s. %s. %s." % (BG_COMMON, en, zh))
    im = Image.open(io.BytesIO(raw)).convert("RGB")
    w, h = im.size
    im = im.crop((0, 0, w, int(h * 0.91)))  # 去底部水印
    target = 960 / 1062
    if im.width / im.height > target:
        nw = int(im.height * target)
        im = im.crop(((im.width - nw) // 2, 0, (im.width + nw) // 2, im.height))
    else:
        nh = int(im.width / target)
        im = im.crop((0, (im.height - nh) // 2, im.width, (im.height + nh) // 2))
    im.resize((960, 1062), Image.LANCZOS).save(dst, "WEBP", quality=85)
    return ("ok", dst.name)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kind", choices=("all", "disks", "backdrops"), default="all")
    ap.add_argument("--style", choices=("glow", "disk"), default="disk")
    ap.add_argument("--ids", default="", help="仅生成指定 tid 的圆盘，逗号分隔")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--workers", type=int, default=WORKERS)
    args = ap.parse_args()
    DISK_DIR.mkdir(parents=True, exist_ok=True)
    BG_DIR.mkdir(parents=True, exist_ok=True)
    jobs = []
    if args.kind in ("all", "disks"):
        tids = [x for x in args.ids.split(",") if x] if args.ids else list(TYPE_DEFS)
        jobs += [("disk", (tid, tier)) for tid in tids if tid in TYPE_DEFS for tier in (0, 1, 2)]
    if args.kind == "all" and not args.ids:
        jobs += [("bg", (i, zh, en)) for i, (zh, en) in enumerate(BACKDROP_PROMPTS)]
    print("待生成：%d 张（并发 %d，风格 %s）" % (len(jobs), args.workers, args.style), flush=True)
    counts = {"ok": 0, "skip": 0, "fail": 0}
    fails = []
    t0 = time.time()
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = {ex.submit((make_disk if k == "disk" else make_backdrop), p, args.force, args.style)
                if k == "disk" else ex.submit(make_backdrop, p, args.force): p
                for k, p in jobs}
        for i, f in enumerate(concurrent.futures.as_completed(futs), 1):
            try:
                st, msg = f.result()
            except Exception as e:
                st, msg = "fail", "%s: %s" % (futs[f], e)
            counts[st] += 1
            if st == "fail":
                fails.append(msg)
            if i % 10 == 0 or i == len(jobs):
                print("  %d/%d ok=%d skip=%d fail=%d %.1f min" %
                      (i, len(jobs), counts["ok"], counts["skip"], counts["fail"],
                       (time.time() - t0) / 60), flush=True)
    print("完成：", counts, flush=True)
    if fails:
        print("失败：", fails, flush=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
