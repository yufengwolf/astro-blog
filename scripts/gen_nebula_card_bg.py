#!/usr/bin/env python3
"""gen_nebula_card_bg.py — 用豆包参考图接口扩图 NASA 星云真图，输出整卡铺底 WebP。

仅处理 astro.json 中 category=nebula 且 image_source=nasa 的对象；保留原图
（image_locked 不动），产物写 docs/assets/backgrounds/nebula-<id>.webp。

天空没有上下：按 ROTATE 表对源图做 90° 旋转，让横幅星云竖置后更贴合竖卡构图
（如玫瑰星云、船底座星云「宇宙悬崖」、哑铃星云、双喷射星星云），再送豆包无缝扩图。
流程：源图旋转 -> 豆包 doubao-image（image=data URI 传参考真图）-> 裁底部 12%
去水印 -> 按 960×1062 竖卡居中裁切 -> WebP。
"""
import argparse
import json
import sys
import time
from io import BytesIO
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gen_galaxy_card_bg import KEEP_FRAC, TARGET, doubao_edit

ROOT = Path(__file__).resolve().parent.parent
ASTRO = ROOT / "docs/data/astro.json"
BG_DIR = ROOT / "docs/assets/backgrounds"

# 源图 -> 竖卡最佳朝向（ROTATE_90 = 逆时针 90°；天空无上下，仅取旋转后构图最饱满者）
ROTATE = {
    "ngc3372": Image.Transpose.ROTATE_90,   # 船底座星云「宇宙悬崖」：横幅云柱竖置
    "rosette": Image.Transpose.ROTATE_90,   # 玫瑰星云：整朵花瓣贴合竖卡
    "m1": Image.Transpose.ROTATE_90,        # 蟹状星云：椭圆云气竖置更饱满
    "m2_9": Image.Transpose.ROTATE_90,      # 双喷射星星云：双极喷流竖向贯穿
    "m27": Image.Transpose.ROTATE_90,       # 哑铃星云：哑铃竖置贴合竖卡
}


def prompt_for(name, name_en):
    return (
        "基于参考图 1 的 NASA 真实天体照片（%s / %s）做无缝扩图润色："
        "严格保留星云原有形态、云气轮廓、尘埃带、亮核、丝状纤维与真实色彩，不重画不改动星云本体。"
        "彻底去除参考图四周的白色/灰色边框和亮角，画面四边全部铺满深空。"
        "向外自然延展深邃宇宙背景：近黑藏蓝色太空、细密微小星点、极淡星云余晖，"
        "与原图色调连续、无拼接缝、无矩形边界感。"
        "星云主体居中并充分铺满画面，四周保留均衡的暗色星空。"
        "纯外太空天文摄影，无边框、无画框、无地平线、无地面、无行星、无人物、无剪影、无文字、无水印、无标志。"
    ) % (name, name_en)


def prepare_source(src, oid):
    im = Image.open(src).convert("RGB")
    if oid in ROTATE:
        im = im.transpose(ROTATE[oid])
    buf = BytesIO()
    im.save(buf, "WEBP", quality=92)
    return buf.getvalue()


def compose(raw_bytes, out_path):
    im = Image.open(BytesIO(raw_bytes)).convert("RGB")
    W, H = im.size
    body = im.crop((0, 0, W, int(H * KEEP_FRAC)))
    scale = TARGET[1] / body.height
    nw, nh = int(round(body.width * scale)), TARGET[1]
    if nw < TARGET[0]:
        scale = TARGET[0] / body.width
        nw, nh = TARGET[0], int(round(body.height * scale))
    rs = body.resize((nw, nh), Image.Resampling.LANCZOS)
    left = (nw - TARGET[0]) // 2
    top = (nh - TARGET[1]) // 2
    out = rs.crop((left, top, left + TARGET[0], top + TARGET[1]))
    out.save(out_path, "WEBP", quality=85, method=6)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="覆盖已有产物")
    ap.add_argument("--only", nargs="*", help="只处理指定 id")
    args = ap.parse_args()

    objs = json.loads(ASTRO.read_text(encoding="utf-8"))["objects"]
    targets = [o for o in objs if o["category"] == "nebula" and o.get("image_source") == "nasa"]
    if args.only:
        targets = [o for o in targets if o["id"] in set(args.only)]
    ok, fail = [], []
    for i, o in enumerate(targets, 1):
        oid = o["id"]
        out = BG_DIR / ("nebula-%s.webp" % oid)
        if out.exists() and not args.force:
            print("[%d/%d] skip %s (exists)" % (i, len(targets), oid), flush=True)
            continue
        src = ROOT / "docs" / o["image"]
        if not src.exists():
            print("[%d/%d] FAIL %s missing %s" % (i, len(targets), oid, src), flush=True)
            fail.append((oid, "missing source"))
            continue
        done, last_err = False, None
        for attempt in range(1, 4):
            try:
                rotated = prepare_source(src, oid)
                raw = doubao_edit_bytes(rotated, prompt_for(o["name"], o["name_en"]))
                compose(raw, out)
                rot = "90" if oid in ROTATE else "0"
                print("[%d/%d] OK   %s (rot=%s) -> %s (%d bytes)" %
                      (i, len(targets), oid, rot, out.name, out.stat().st_size), flush=True)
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


def doubao_edit_bytes(webp_bytes, prompt, timeout=300):
    import base64
    import urllib.request
    data_uri = "data:image/webp;base64," + base64.b64encode(webp_bytes).decode("ascii")
    body = {"model": "doubao-image", "prompt": prompt, "size": "1024x1024",
            "n": 1, "response_format": "url", "image": data_uri}
    req = urllib.request.Request(
        "http://127.0.0.1:9090/v1/images/generations",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        resp = json.loads(r.read().decode("utf-8"))
    url = (resp.get("data") or [{}])[0].get("url")
    if not url:
        raise RuntimeError("豆包返回无图像 URL")
    with urllib.request.urlopen(url, timeout=timeout) as ir:
        return ir.read()


if __name__ == "__main__":
    main()
