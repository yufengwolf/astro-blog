#!/usr/bin/env python3
"""gen_galaxy_card_bg.py — 用豆包参考图接口扩图 NASA 星系真图，输出整卡铺底 WebP。

仅处理 astro.json 中 category=galaxy 且 image_source=nasa 的对象；
保留原图（image_locked 不动），产物写 docs/assets/backgrounds/galaxy-<id>.webp。
流程：豆包 doubao-image（image=data URI 传参考真图）→ 裁底部 12% 去水印 →
底部镜像暗星空延展使星系落在上方约 1/3 → 960×1062 WebP。
"""
import argparse
import base64
import json
import time
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
ASTRO = ROOT / "docs/data/astro.json"
BG_DIR = ROOT / "docs/assets/backgrounds"
DOUBAO = "http://127.0.0.1:9090/v1/images/generations"
TARGET = (960, 1062)
KEEP_FRAC = 0.88          # 裁掉底部 12% 平台水印
EXTEND_H = 2288           # 扩到该高度后星系核心约在上方 1/3


def prompt_for(name, name_en):
    return (
        "基于参考图 1 的 NASA 真实天体照片（%s / %s）做无缝扩图润色："
        "严格保留星系原有形态、旋臂/尘埃带/核球、恒星形成亮结与色彩，不重画不改动星系本体。"
        "彻底去除参考图四周的白色/灰色边框和亮角，画面四边全部铺满深空。"
        "向外自然延展深邃宇宙背景：近黑藏蓝色太空、细密微小星点、极淡尘埃丝，"
        "与原图色调连续、无拼接缝、无矩形边界感。"
        "星系位于画面中上部，下方保留大片纯净暗色星空。"
        "纯外太空天文摄影，无边框、无画框、无地平线、无地面、无行星、无人物、无剪影、无文字、无水印、无标志。"
    ) % (name, name_en)


def doubao_edit(image_path, prompt, timeout=300):
    data_uri = "data:image/webp;base64," + base64.b64encode(image_path.read_bytes()).decode("ascii")
    body = {
        "model": "doubao-image",
        "prompt": prompt,
        "size": "1024x1024",
        "n": 1,
        "response_format": "url",
        "image": data_uri,
    }
    req = urllib.request.Request(
        DOUBAO, data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        resp = json.loads(r.read().decode("utf-8"))
    url = (resp.get("data") or [{}])[0].get("url")
    if not url:
        raise RuntimeError("豆包返回无图像 URL")
    with urllib.request.urlopen(url, timeout=timeout) as ir:
        return ir.read()


def _dark_patch(body, ext):
    """从主体四个暗角中挑最暗的一块，铺成 ext 高的纯净暗星空延展带。

    不能镜像底边：部分星系（M33/M87/NGC1300 等）底边仍有星系外缘，
    镜像会把星系复制一份到卡片下方。
    """
    W, H = body.size
    k = min(W, H) // 5
    cands = [
        body.crop((0, 0, k, k)), (body.crop((W - k, 0, W, k))),
        body.crop((0, int(H * 0.6) - k, k, int(H * 0.6))),
        body.crop((W - k, int(H * 0.6) - k, W, int(H * 0.6))),
    ]
    patch = min(cands, key=lambda p: float(np.asarray(p).astype(np.float32).mean()))
    # 横向镜像平铺到全宽，再纵向拉伸到 ext 高，逐步压暗
    half = Image.new("RGB", (W, k))
    n = (W + k - 1) // k
    for i in range(n):
        tile = patch.transpose(Image.Transpose.FLIP_LEFT_RIGHT) if i % 2 else patch
        half.paste(tile, (i * k, 0))
    band = half.resize((W, ext), Image.Resampling.BICUBIC)
    arr = np.asarray(band).astype(np.float32)
    fade = np.linspace(0.82, 0.50, ext, dtype=np.float32)[:, None, None]
    return Image.fromarray(np.clip(arr * fade, 0, 255).astype(np.uint8))


def compose(raw_bytes, out_path):
    from io import BytesIO
    im = Image.open(BytesIO(raw_bytes)).convert("RGB")
    W, H = im.size
    keep = int(H * KEEP_FRAC)
    body = im.crop((0, 0, W, keep))
    ext = max(1, EXTEND_H - keep)
    canvas = Image.new("RGB", (W, EXTEND_H))
    canvas.paste(body, (0, 0))
    canvas.paste(_dark_patch(body, ext), (0, keep))
    out = canvas.resize(TARGET, Image.Resampling.LANCZOS)
    out.save(out_path, "WEBP", quality=85, method=6)


def fix_bottom(out_path):
    """对已生成的 WebP 替换下方 32% 为暗星空延展，消除镜像造成的星系重复与硬接缝。"""
    im = Image.open(out_path).convert("RGB")
    W, H = im.size
    y0 = int(H * 0.68)
    ramp = int(H * 0.14)
    upper = im.crop((0, 0, W, y0 + ramp))
    ext = H - y0
    patch = _dark_patch(upper.crop((0, 0, W, y0)), ext)
    # 在 y0..y0+ramp 区间把原图渐进融入暗星空，再接纯净暗带
    base = np.asarray(upper.crop((0, y0, W, y0 + ramp))).astype(np.float32)
    phead = np.asarray(patch.crop((0, 0, W, ramp))).astype(np.float32)
    alpha = np.linspace(0, 1, ramp, dtype=np.float32)[:, None, None]
    blend = Image.fromarray(np.clip(base * (1 - alpha) + phead * alpha, 0, 255).astype(np.uint8))
    out = Image.new("RGB", (W, H))
    out.paste(upper.crop((0, 0, W, y0)), (0, 0))
    out.paste(blend, (0, y0))
    out.paste(patch.crop((0, ramp, W, ext)), (0, y0 + ramp))
    out.save(out_path, "WEBP", quality=85, method=6)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="覆盖已有产物")
    ap.add_argument("--fix-bottom", action="store_true", help="只修已有产物的底部镜像重复")
    ap.add_argument("--only", nargs="*", help="只处理指定 id")
    args = ap.parse_args()

    if args.fix_bottom:
        files = sorted(BG_DIR.glob("galaxy-*.webp"))
        for f in files:
            fix_bottom(f)
            print("fixed %s" % f.name, flush=True)
        return

    objs = json.loads(ASTRO.read_text(encoding="utf-8"))["objects"]
    targets = [o for o in objs if o["category"] == "galaxy" and o.get("image_source") == "nasa"]
    if args.only:
        targets = [o for o in targets if o["id"] in set(args.only)]
    ok, fail = [], []
    for i, o in enumerate(targets, 1):
        oid = o["id"]
        out = BG_DIR / ("galaxy-%s.webp" % oid)
        if out.exists() and not args.force:
            print("[%d/%d] skip %s (exists)" % (i, len(targets), oid), flush=True)
            continue
        src = ROOT / "docs" / o["image"]
        if not src.exists():
            print("[%d/%d] FAIL %s missing %s" % (i, len(targets), oid, src), flush=True)
            fail.append((oid, "missing source"))
            continue
        done = False
        last_err = None
        for attempt in range(1, 4):
            try:
                raw = doubao_edit(src, prompt_for(o["name"], o["name_en"]))
                compose(raw, out)
                print("[%d/%d] OK   %s -> %s (%d bytes)" %
                      (i, len(targets), oid, out.name, out.stat().st_size), flush=True)
                ok.append(oid)
                done = True
                break
            except Exception as e:
                last_err = "%s: %s" % (type(e).__name__, e)
                print("[%d/%d] retry %d %s (%s)" % (i, len(targets), attempt, oid, last_err), flush=True)
                time.sleep(3 * attempt)
        if not done:
            fail.append((oid, last_err))
    print("SUMMARY ok=%d fail=%d" % (len(ok), len(fail)), flush=True)
    for oid, err in fail:
        print("  FAIL %s: %s" % (oid, err), flush=True)


if __name__ == "__main__":
    main()
