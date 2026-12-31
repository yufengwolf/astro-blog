#!/usr/bin/env python3
"""gen_deepsky_card_bg.py — 深空天体整卡背景（NASA 真图无缝铺底，不引入 AI 幻觉）。

用于星团 / 大尺度结构 / 星系 / 星云的整卡铺底与弹窗 hero：
  - 有 NASA 真图者（image_source=nasa 或后续补录的真图），以真实照片为主体，
    按「天空无上下」允许 90° 旋转贴合竖卡，四边羽化融入程序化暗星空底，
    彻底消除源图矩形边界，无 AI 球体 / 异物幻觉。
产物：docs/assets/backgrounds/deepsky-<id>.webp（960×1062）。原图与 astro.json 不动。
"""
import argparse
import hashlib
import json
import random
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
ASTRO = ROOT / "docs/data/astro.json"
BG_DIR = ROOT / "docs/assets/backgrounds"
TARGET = (960, 1062)

# 天空无上下：横幅源图旋转 90° 后更贴合竖卡构图
ROTATE = {
    "r136": Image.Transpose.ROTATE_90,
    "omega_cen": Image.Transpose.ROTATE_90,
    "ngc3372": Image.Transpose.ROTATE_90,
}

# 全天投影图保留完整轮廓，不 cover 裁切
CONTAIN_IDS = {"observable_universe"}


def starfield(w, h, base_rgb, seed):
    """生成与源图色温协调的暗星空底：近黑蓝底 + 细密微星 + 极淡云雾。"""
    rng = random.Random(seed)
    r, g, b = [int(c * 0.28) for c in base_rgb]
    r, g, b = min(r, 18) + 4, min(g, 20) + 6, min(b, 32) + 12
    arr = np.zeros((h, w, 3), dtype=np.uint8)
    arr[:, :, 0], arr[:, :, 1], arr[:, :, 2] = r, g, b
    yy, xx = np.mgrid[0:h, 0:w]
    cloud = (np.sin(xx / 170.0 + rng.random() * 6) * np.cos(yy / 210.0 + rng.random() * 6)
             + 0.5 * np.sin((xx + yy) / 310.0 + rng.random() * 6))
    cloud = np.clip(cloud * 3.0, 0, 8).astype(np.uint8)
    arr = np.clip(arr.astype(np.int16) + cloud[:, :, None], 0, 255).astype(np.uint8)
    im = Image.fromarray(arr, "RGB")
    d = ImageDraw.Draw(im, "RGBA")
    for _ in range(1600):
        x, y = rng.randrange(w), rng.randrange(h)
        br = rng.randint(45, 190)
        sz = 1 if rng.random() < 0.88 else 2
        tint = rng.choice(((br, br, min(255, br + 25)),
                           (min(255, br + 20), br, max(0, br - 20)),
                           (br, br, br)))
        d.ellipse((x, y, x + sz, y + sz), fill=tint + (rng.randint(90, 220),))
    return im


def corner_rgb(im):
    w, h = im.size
    pts = []
    for box in ((0, 0, w // 8, h // 8), (w - w // 8, 0, w, h // 8),
                (0, h - h // 8, w // 8, h), (w - w // 8, h - h // 8, w, h)):
        crop = np.asarray(im.crop(box), dtype=np.float32)
        pts.append(np.median(crop.reshape(-1, 3), axis=0))
    return tuple(float(v) for v in np.median(np.stack(pts), axis=0))


def radial_mask(w, h):
    """中心亮、四周渐隐的椭圆径向遮罩，用于全天投影图消除外框。"""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    r = np.sqrt(((xx - w / 2) / (w * 0.36)) ** 2 + ((yy - h / 2) / (h * 0.30)) ** 2)
    a = np.clip((1.0 - r) / 0.22, 0, 1)
    a = a * a * (3 - 2 * a)
    return Image.fromarray((a * 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(radius=5))


def feather_mask(w, h, frac=0.14):
    """四边平滑归零的 alpha 遮罩（先 smoothstep 再轻度模糊）。"""
    fx, fy = max(8, int(w * frac)), max(8, int(h * frac))
    xx = np.minimum(np.arange(w), w - 1 - np.arange(w)).astype(np.float32) / fx
    yy = np.minimum(np.arange(h), h - 1 - np.arange(h)).astype(np.float32) / fy
    ax = np.clip(xx, 0, 1)
    ay = np.clip(yy, 0, 1)
    ax = ax * ax * (3 - 2 * ax)
    ay = ay * ay * (3 - 2 * ay)
    m = (ay[:, None] * ax[None, :] * 255).astype(np.uint8)
    return Image.fromarray(m, "L").filter(ImageFilter.GaussianBlur(radius=6))


def build_card(src, oid, out_path):
    im = Image.open(src).convert("RGB")
    if oid in ROTATE:
        im = im.transpose(ROTATE[oid])
    W, H = TARGET
    base = corner_rgb(im)
    # 暗底星团/星系团适度提亮，避免星点淹没
    lum = float(np.mean(np.asarray(im, dtype=np.float32)))
    if lum < 48:
        gamma = min(0.78, max(0.55, 0.55 + lum / 130.0))
        lut = np.array([min(255, int(255 * (v / 255.0) ** gamma)) for v in range(256)], dtype=np.uint8)
        im = Image.fromarray(lut[np.asarray(im)], "RGB")
    bg = starfield(W, H, base, hashlib.blake2b(oid.encode(), digest_size=4).hexdigest())

    if oid in CONTAIN_IDS:
        im.thumbnail((int(W * 0.74), int(H * 0.58)), Image.Resampling.LANCZOS)
        box = ((W - im.width) // 2, (H - im.height) // 2)
        # 源图自带纯黑矩形底：按亮度提取全天椭圆轮廓作为 alpha，杜绝黑框
        sig = np.clip((np.asarray(im, dtype=np.float32).max(axis=2) - 12) / 30.0, 0, 1)
        src_mask = Image.fromarray((sig * 255).astype(np.uint8), "L").filter(
            ImageFilter.GaussianBlur(radius=2))
        mask = Image.new("L", (W, H), 0)
        mask.paste(src_mask, box)
    else:
        scale = max(W / im.width, H / im.height)
        nw, nh = int(round(im.width * scale)), int(round(im.height * scale))
        im = im.resize((nw, nh), Image.Resampling.LANCZOS)
        box = ((nw - W) // 2, (nh - H) // 2)
        im = im.crop((box[0], box[1], box[0] + W, box[1] + H))
        box = (0, 0)
        mask = feather_mask(W, H, 0.16)

    if im.size != (W, H):
        canvas = Image.new("RGB", (W, H), (5, 8, 16))
        canvas.paste(im, box)
        im = canvas
    bg.paste(im, (0, 0), mask)
    arr = np.asarray(bg, dtype=np.float32)
    yy = np.linspace(0, 1, H, dtype=np.float32)[:, None, None]
    vign = 1.0 - 0.22 * np.clip((yy - 0.68) / 0.32, 0, 1) ** 1.4
    vign = vign - 0.10 * np.clip((0.16 - yy) / 0.16, 0, 1)
    bg = Image.fromarray(np.clip(arr * vign, 0, 255).astype(np.uint8), "RGB")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    bg.save(out_path, "WEBP", quality=85, method=6)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--extra", nargs="*", help="额外处理的对象 id（如补了 NASA 真图的对象）")
    args = ap.parse_args()

    objs = json.loads(ASTRO.read_text(encoding="utf-8"))["objects"]
    # 星云/星系 NASA 真图已由 gen_nebula_card_bg.py / gen_galaxy_card_bg.py 处理；
    # 这里负责星团与大尺度结构，以及 --extra 指定的补图对象
    extra = set(args.extra or [])
    targets = [o for o in objs if o["id"] in extra or (
        o["category"] in ("cluster", "structure") and o.get("image_source") == "nasa")]
    if args.only:
        targets = [o for o in targets if o["id"] in set(args.only)]
    ok, fail = [], []
    for i, o in enumerate(targets, 1):
        oid = o["id"]
        out = BG_DIR / ("deepsky-%s.webp" % oid)
        if out.exists() and not args.force:
            print("[%d/%d] skip %s" % (i, len(targets), oid))
            continue
        src = ROOT / "docs" / o["image"]
        if not src.exists():
            print("[%d/%d] FAIL %s missing %s" % (i, len(targets), oid, src))
            fail.append(oid)
            continue
        try:
            build_card(src, oid, out)
            print("[%d/%d] OK   %-20s %d bytes" % (i, len(targets), oid, out.stat().st_size), flush=True)
            ok.append(oid)
        except Exception as e:
            print("[%d/%d] FAIL %s %s: %s" % (i, len(targets), oid, type(e).__name__, e), flush=True)
            fail.append(oid)
    print("SUMMARY ok=%d fail=%d" % (len(ok), len(fail)))


if __name__ == "__main__":
    main()
