#!/usr/bin/env python3
"""gen_deepsky_procedural.py — 无 NASA 真图深空对象的整卡渲染（零 AI 幻觉）。

豆包纯文生图在星团/星系团上稳定出现「圆球 / 单星系」幻觉，且接口一度 502；
对无真图对象改用可控的程序化天文渲染，按各天体真实形态（疏散/球状星团、
星系团、大尺度星系纤维、哈勃型星系、发射星云弧）生成 960×1062 整卡背景，
弹窗原图与署名保持不变，后续若补到 NASA 真图可直接覆盖同名产物。
"""
import hashlib
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
ASTRO = ROOT / "docs/data/astro.json"
BG_DIR = ROOT / "docs/assets/backgrounds"
W, H = 960, 1062


def rng_for(oid):
    return np.random.default_rng(int.from_bytes(hashlib.blake2b(oid.encode(), digest_size=4).digest(), "big"))


def base_canvas(seed, base=(5, 8, 18), milky_way=False):
    arr = np.zeros((H, W, 3), dtype=np.float32)
    arr[:, :, 0], arr[:, :, 1], arr[:, :, 2] = base
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    # 极淡背景云雾
    cloud = (np.sin(xx / 210 + seed.random() * 6) * np.cos(yy / 270 + seed.random() * 6)
             + 0.5 * np.sin((xx + yy) / 380 + seed.random() * 6))
    arr += np.clip(cloud[:, :, None] * 2.5, 0, 6)
    if milky_way:
        # 斜向淡银河带
        d = (yy - 0.62 * xx - 140) / 320.0
        mw = np.exp(-d * d) * 12.0
        arr += mw[:, :, None] * np.array([0.85, 0.92, 1.15], dtype=np.float32)
    return arr


def stamp_glow(arr, cx, cy, sx, sy, angle, color, amp):
    """局部旋转椭圆高斯光斑（用于星系包层、星云云气、亮星晕）。"""
    r = max(sx, sy) * 3.2
    x0, x1 = max(0, int(cx - r)), min(W, int(cx + r) + 1)
    y0, y1 = max(0, int(cy - r)), min(H, int(cy + r) + 1)
    if x1 <= x0 or y1 <= y0:
        return
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    dx, dy = xx - cx, yy - cy
    ca, sa = math.cos(angle), math.sin(angle)
    u = (dx * ca + dy * sa) / max(sx, 0.5)
    v = (-dx * sa + dy * ca) / max(sy, 0.5)
    g = np.exp(-0.5 * (u * u + v * v)) * amp
    arr[y0:y1, x0:x1] += g[:, :, None] * np.asarray(color, dtype=np.float32)


def stamp_star(arr, x, y, amp, color, size=1.0, spike=0.0):
    ix, iy = int(round(x)), int(round(y))
    if ix < 3 or ix >= W - 3 or iy < 3 or iy >= H - 3:
        return
    r = max(2, int(3 * size))
    yy, xx = np.mgrid[iy - r:iy + r + 1, ix - r:ix + r + 1].astype(np.float32)
    d2 = (xx - x) ** 2 + (yy - y) ** 2
    g = np.exp(-d2 / (2.0 * max(0.55, size) ** 2)) * amp
    if spike > 0:
        g += np.exp(-((xx - x) ** 2 / 1.1 + (yy - y) ** 2 / (spike * spike))) * amp * 0.34
        g += np.exp(-((yy - y) ** 2 / 1.1 + (xx - x) ** 2 / (spike * spike))) * amp * 0.34
    arr[iy - r:iy + r + 1, ix - r:ix + r + 1] += g[:, :, None] * np.asarray(color, dtype=np.float32)


def scatter_field(arr, rng, n=1400, amp=(18, 95)):
    xs = rng.uniform(0, W, n)
    ys = rng.uniform(0, H, n)
    br = rng.uniform(*amp, n) * rng.choice([1, 1, 1, 1.5], n)
    for x, y, b in zip(xs, ys, br):
        tint = rng.choice(((0.78, 0.86, 1.0), (1.0, 0.94, 0.82), (1.0, 1.0, 1.0)))
        stamp_star(arr, x, y, b, tint, size=0.65 if b < 55 else 0.9)


def finish(arr, path, gamma=0.76):
    # 底部轻微压暗保证文字可读
    yy = np.linspace(0, 1, H, dtype=np.float32)[:, None, None]
    arr = arr * (1.0 - 0.24 * np.clip((yy - 0.65) / 0.35, 0, 1) ** 1.5)
    out = np.clip(arr * 1.28, 0, 255) / 255.0
    out = np.power(out, gamma) * 255.0
    Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGB").save(path, "WEBP", quality=86, method=6)


# ---------------- 星团 ----------------
def render_cluster(oid, arr, rng):
    cx, cy = W * 0.5, H * 0.46
    if oid == "hyades":  # V 字疏散星团，黄白巨星为主
        v_start = (W * 0.24, H * 0.30)
        for branch, end in enumerate(((W * 0.78, H * 0.62), (W * 0.70, H * 0.24))):
            for t in np.linspace(0.08, 1.0, 12):
                x = v_start[0] + (end[0] - v_start[0]) * t + rng.normal(0, 24)
                y = v_start[1] + (end[1] - v_start[1]) * t + rng.normal(0, 24)
                col = (1.0, 0.84, 0.62) if rng.random() < 0.65 else (1.0, 0.97, 0.90)
                amp = rng.uniform(140, 260)
                stamp_glow(arr, x, y, 9, 9, 0, col, amp * 0.18)
                stamp_star(arr, x, y, amp, col, size=1.5, spike=11)
        for _ in range(420):
            a, rr = rng.uniform(0, 2 * math.pi), abs(rng.normal(0, 240))
            stamp_star(arr, cx + rr * math.cos(a), cy + rr * math.sin(a),
                       rng.uniform(15, 70), (1, 0.92, 0.8), 0.7)
    elif oid == "m67":  # 古老 rich 疏散星团，金黄密集
        stamp_glow(arr, cx, cy, 270, 260, 0, (0.9, 0.82, 0.62), 18)
        for _ in range(1500):
            rr = abs(rng.normal(0, 175))
            a = rng.uniform(0, 2 * math.pi)
            col = (1.0, 0.88, 0.66) if rng.random() < 0.72 else (0.82, 0.90, 1.0)
            stamp_star(arr, cx + rr * math.cos(a), cy + rr * math.sin(a),
                       rng.uniform(40, 200), col, size=0.9)
    elif oid == "m7":  # 托勒密星团，亮蓝白星散布银河
        for _ in range(65):
            rr = abs(rng.normal(0, 250))
            a = rng.uniform(0, 2 * math.pi)
            col = (0.78, 0.88, 1.0) if rng.random() < 0.7 else (1, 0.95, 0.85)
            amp = rng.uniform(150, 300)
            stamp_glow(arr, cx + rr * math.cos(a), cy + rr * math.sin(a), 8, 8, 0, col, amp * 0.15)
            stamp_star(arr, cx + rr * math.cos(a), cy + rr * math.sin(a), amp, col, 1.4, spike=9)
    elif oid == "ngc4755":  # 珠宝盒：中央红超巨星 + 蓝白星 + 淡红星云
        for _ in range(28):
            stamp_glow(arr, cx + rng.normal(0, 110), cy + rng.normal(0, 120),
                       260, 210, 0.3, (0.75, 0.28, 0.26), 2.2)
        stamp_glow(arr, cx, cy, 16, 16, 0, (1.0, 0.45, 0.28), 110)
        stamp_star(arr, cx, cy, 240, (1.0, 0.48, 0.30), 2.0, spike=16)
        for _ in range(45):
            rr = abs(rng.normal(0, 105))
            a = rng.uniform(0, 2 * math.pi)
            stamp_star(arr, cx + rr * math.cos(a), cy + rr * math.sin(a),
                       rng.uniform(110, 240), (0.74, 0.86, 1.0), 1.3, spike=8)
    elif oid == "m13":  # 球状星团：King 分布 + 银白核心雾 + 红巨星
        stamp_glow(arr, cx, cy, 220, 220, 0, (0.90, 0.94, 1.0), 22)
        stamp_glow(arr, cx, cy, 90, 90, 0, (1.0, 0.98, 0.92), 28)
        for _ in range(7000):
            rr = min(460, abs(rng.normal(0, 150)))
            a = rng.uniform(0, 2 * math.pi)
            x, y = cx + rr * math.cos(a), cy + rr * math.sin(a) * 0.96
            col = (1.0, 0.66, 0.45) if rng.random() < 0.045 else (
                (0.92, 0.95, 1.0) if rng.random() < 0.7 else (1.0, 0.92, 0.78))
            stamp_star(arr, x, y, rng.uniform(30, 155) * (1.25 if rr < 120 else 1.0), col, 0.62)


# ---------------- 星系团 / 大尺度结构 ----------------
def render_galaxy_cluster(oid, arr, rng):
    cx, cy = W * 0.5, H * 0.48
    if oid in ("laniakea", "hercules_corona_wall"):
        # 大尺度星系纤维 / 长城：无数极细小微星系斑沿带状分布
        n = 2600 if oid == "laniakea" else 1900
        for _ in range(n):
            if oid == "laniakea":
                t = rng.uniform(0, 1)
                x = W * (0.12 + 0.76 * t) + rng.normal(0, 110)
                y = H * (0.72 - 0.45 * t) + rng.normal(0, 100)
            else:
                x = rng.uniform(0.04 * W, 0.96 * W)
                y = H * 0.5 + rng.normal(0, 88) + 45 * math.sin(x / 190)
            col = rng.choice(((1.0, 0.86, 0.64), (0.78, 0.88, 1.0), (1.0, 0.96, 0.88)))
            stamp_glow(arr, x, y, rng.uniform(1.6, 5.5), rng.uniform(1.1, 3.2),
                       rng.uniform(0, math.pi), col, rng.uniform(18, 85))
        return

    n = {"coma_cluster": 620, "abell_0426": 400, "hydra_cluster": 260,
         "fornax_cluster": 260, "hercules_cluster": 220, "cancer_cluster": 230,
         "eridanus_cluster": 180, "oph_cluster": 200, "local_group": 70}[oid]
    spread = 330 if oid in ("coma_cluster", "abell_0426") else 260
    stamp_glow(arr, cx, cy, spread * 0.8, spread * 0.7, 0, (0.55, 0.68, 0.95), 6)
    for i in range(n):
        rr = min(spread * 1.35, abs(rng.normal(0, spread * 0.52)))
        a = rng.uniform(0, 2 * math.pi)
        x, y = cx + rr * math.cos(a), cy + rr * math.sin(a) * 0.9
        big = (i < (2 if oid == "coma_cluster" else 1))
        sx = rng.uniform(14, 34) if big else rng.uniform(3.0, 12.0)
        sy = sx * rng.uniform(0.42, 0.92)
        col = rng.choice(((1.0, 0.88, 0.68), (1.0, 0.95, 0.85),
                          (0.82, 0.89, 1.0), (0.96, 0.84, 0.74)))
        amp = rng.uniform(90, 170) if big else rng.uniform(30, 105)
        stamp_glow(arr, x, y, sx, sy, rng.uniform(0, math.pi), col, amp)
        stamp_glow(arr, x, y, max(1.0, sx * 0.28), max(1.0, sy * 0.28), 0, col, amp * 0.8)
    # 前景几颗带衍射芒的亮星
    for _ in range(7):
        x, y = rng.uniform(40, W - 40), rng.uniform(40, H - 40)
        stamp_star(arr, x, y, rng.uniform(130, 220), (0.85, 0.92, 1.0), 1.5, spike=12)


# ---------------- 单个星系 ----------------
def spiral_galaxy(arr, rng, cx, cy, radius, tilt, arms=2, hii=True, dust=True):
    """连续亮度场旋涡星系：盘面 + 柔和扰动旋臂 + 离散 HII/尘埃，避免几何螺旋线感。"""
    pad = int(radius * 1.4)
    x0, x1 = max(0, int(cx - pad)), min(W, int(cx + pad) + 1)
    y0, y1 = max(0, int(cy - pad)), min(H, int(cy + pad) + 1)
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    dx, dy = xx - cx, yy - cy
    r = np.sqrt(dx * dx + (dy / max(tilt, 0.08)) ** 2) / radius
    th = np.arctan2(dy / max(tilt, 0.08), dx)
    disk = np.exp(-r * r * 1.5) * 24 + np.exp(-r * r * 5.5) * 42
    phase = (arms * (th - 2.6 * np.log(np.maximum(r, 0.06)))
             + 0.85 * np.sin(r * 11 + 1.2) + 0.55 * np.sin(th * 4 + r * 7))
    arm = (np.clip(np.cos(phase), 0, 1) ** 2.0
           * np.exp(-((r - 0.44) / 0.44) ** 2) * (r > 0.07))
    noise = rng.normal(1.0, 0.16, (y1 - y0, x1 - x0)).astype(np.float32)
    lum = (disk + arm * 30) * np.clip(noise, 0.55, 1.45)
    patch = np.zeros((y1 - y0, x1 - x0, 3), dtype=np.float32)
    patch += lum[:, :, None] * np.array([0.72, 0.84, 1.0], dtype=np.float32)
    patch += np.exp(-r * r * 13)[:, :, None] * 90 * np.array([1.0, 0.90, 0.72], dtype=np.float32)
    arr[y0:y1, x0:x1] += patch
    for _ in range(int(110 * arms)):
        t = rng.uniform(0.14, 0.96)
        k = rng.integers(0, arms)
        th0 = k * 2 * math.pi / arms + 2.6 * math.log(t) + rng.normal(0, 0.26)
        x, y = cx + radius * t * math.cos(th0), cy + radius * t * tilt * math.sin(th0)
        if hii and rng.random() < 0.42:
            stamp_glow(arr, x, y, rng.uniform(4, 11), rng.uniform(3, 8), 0,
                       (1.0, 0.42, 0.52), rng.uniform(14, 40))
        if dust and rng.random() < 0.35:
            stamp_glow(arr, x + rng.normal(0, 8), y + rng.normal(0, 8),
                       rng.uniform(6, 16), rng.uniform(2, 5), th0,
                       (0.03, 0.03, 0.05), rng.uniform(14, 30))


def render_galaxy(oid, arr, rng):
    cx, cy = W * 0.5, H * 0.48
    if oid == "ic1101":
        for s, a in ((330, 26), (220, 46), (110, 72), (42, 110)):
            stamp_glow(arr, cx, cy, s, s * 0.88, 0.25, (1.0, 0.89, 0.70), a)
        for _ in range(90):
            x, y = rng.uniform(0, W), rng.uniform(0, H)
            stamp_glow(arr, x, y, rng.uniform(2, 7), rng.uniform(1.5, 4),
                       rng.uniform(0, math.pi), (1, 0.9, 0.75), rng.uniform(15, 55))
    elif oid == "ngc3115":  # 侧向透镜星系
        tilt = 0.16
        stamp_glow(arr, cx, cy, 350, 42 * tilt + 8, -0.22, (0.95, 0.86, 0.70), 42)
        stamp_glow(arr, cx, cy, 165, 62, -0.22, (1.0, 0.92, 0.78), 78)
        stamp_glow(arr, cx, cy, 52, 48, 0, (1.0, 0.96, 0.86), 115)
        for t in np.linspace(-0.85, 0.85, 90):
            stamp_glow(arr, cx + 330 * t * math.cos(-0.22), cy + 330 * t * math.sin(-0.22),
                       12, 2.2, -0.22, (0.05, 0.05, 0.08), 24)
    elif oid == "ngc6946":
        spiral_galaxy(arr, rng, cx, cy, 300, 0.82, arms=4, hii=True, dust=True)
    elif oid == "ngc4651":  # 伞状：漩涡 + 长潮汐星流
        spiral_galaxy(arr, rng, cx + 40, cy - 60, 230, 0.72, arms=2, hii=True, dust=False)
        for t in np.linspace(0, 1, 160):
            ang = -0.6 + t * 2.3
            x = cx - 40 - 250 * t + 30 * math.sin(t * 4)
            y = cy + 160 + 170 * math.sin(ang) * 0.7
            stamp_glow(arr, x, y, 10, 5, ang, (0.74, 0.85, 1.0), 16 * (1 - t * 0.5))
    elif oid == "ngc4490":  # 不规则棒旋
        stamp_glow(arr, cx, cy, 250, 170, 0.5, (0.72, 0.82, 1.0), 26)
        for _ in range(180):
            x, y = cx + rng.normal(0, 120), cy + rng.normal(0, 110)
            col = rng.choice(((0.74, 0.86, 1.0), (1.0, 0.55, 0.62), (1, 0.94, 0.84)))
            stamp_glow(arr, x, y, rng.uniform(6, 22), rng.uniform(4, 14),
                       rng.uniform(0, math.pi), col, rng.uniform(10, 38))
        stamp_glow(arr, cx + 30, cy - 10, 48, 34, 0.5, (1, 0.92, 0.78), 80)
    elif oid == "ngc4438":  # 扰动旋涡 + 潮汐尾
        spiral_galaxy(arr, rng, cx + 40, cy - 20, 240, 0.64, arms=2, hii=False, dust=True)
        for t in np.linspace(0, 1, 130):
            x, y = cx - 60 - 260 * t, cy + 40 + 190 * t ** 1.4
            stamp_glow(arr, x + rng.normal(0, 12), y + rng.normal(0, 12),
                       11, 6, 0.6, (0.72, 0.84, 1.0), 22 * (1 - t * 0.6))
    elif oid == "ngc6822":  # 低表面亮度矮不规则星系
        for _ in range(120):
            x, y = cx + rng.normal(0, 150), cy + rng.normal(0, 170)
            stamp_glow(arr, x, y, rng.uniform(25, 65), rng.uniform(20, 50),
                       0, (0.45, 0.55, 0.80), 3.5)
        for _ in range(45):
            x, y = cx + rng.normal(0, 130), cy + rng.normal(0, 150)
            stamp_glow(arr, x, y, rng.uniform(8, 24), rng.uniform(6, 18),
                       0, (0.95, 0.48, 0.60), rng.uniform(10, 28))
        for _ in range(400):
            stamp_star(arr, cx + rng.normal(0, 175), cy + rng.normal(0, 185),
                       rng.uniform(15, 70), (0.8, 0.88, 1.0), 0.7)


# ---------------- 发射星云弧 ----------------
def render_barnards_loop(arr, rng):
    cx, cy = W * 0.5, H * 0.56
    # 半圆弧氢 alpha 发射云带
    for t in np.linspace(math.pi * 0.98, math.pi * 2.02, 220):
        r = 330 + 22 * math.sin(t * 5)
        x = cx + r * math.cos(t) + rng.normal(0, 12)
        y = cy + r * 0.88 * math.sin(t) + rng.normal(0, 12)
        for _ in range(3):
            stamp_glow(arr, x + rng.normal(0, 16), y + rng.normal(0, 16),
                       rng.uniform(10, 26), rng.uniform(8, 20), t,
                       (0.85, 0.30, 0.38), rng.uniform(0.8, 2.4))
    for _ in range(90):
        stamp_star(arr, cx + rng.normal(0, 240), cy + rng.normal(0, 240),
                   rng.uniform(40, 150), (0.76, 0.86, 1.0), 0.9, spike=6 if rng.random() < 0.1 else 0)


CLUSTERS = {"hyades", "m67", "m7", "ngc4755", "m13"}
GALAXIES = {"ic1101", "ngc6946", "ngc3115", "ngc4651", "ngc4490", "ngc4438", "ngc6822"}


def main():
    objs = json.loads(ASTRO.read_text(encoding="utf-8"))["objects"]
    done = {o["id"] for o in objs if (BG_DIR / ("deepsky-%s.webp" % o["id"])).exists()}
    targets = [o for o in objs if o.get("image_source") == "programmatic"
               and o["category"] in ("cluster", "structure", "galaxy", "nebula")
               and o["id"] not in done]
    for o in targets:
        oid = o["id"]
        rng = rng_for(oid)
        mw = oid in ("hyades", "m7", "ngc4755", "local_group")
        arr = base_canvas(rng, milky_way=mw)
        scatter_field(arr, rng, 1500)
        if oid in CLUSTERS:
            render_cluster(oid, arr, rng)
        elif o["category"] == "structure":
            render_galaxy_cluster(oid, arr, rng)
        elif oid in GALAXIES:
            render_galaxy(oid, arr, rng)
        elif oid == "barnards_loop":
            render_barnards_loop(arr, rng)
        else:
            continue
        finish(arr, BG_DIR / ("deepsky-%s.webp" % oid))
        print("OK %-22s %d bytes" % (oid, (BG_DIR / ("deepsky-%s.webp" % oid)).stat().st_size), flush=True)
    print("total deepsky:", len(list(BG_DIR.glob("deepsky-*.webp"))))


if __name__ == "__main__":
    main()
