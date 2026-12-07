#!/usr/bin/env python3
"""gen_catalog_images.py — 目录级恒星的共享程序化示意图（10 张，非 8870 张）。

复用 build_star_images.py 已拍板的「光谱型统一外观」方案：
  每种光谱型一张居中正圆盘（r=210 / smoothstep 边缘 / 圆外全透明 / 无光晕），
  8870 颗目录级恒星按 tex 字段共享同一张图，避免仓库增加 8870 张图片。

源：generated-images/type_<tid>.png（豆包 AI 模板）；缺失时用程序化盘兜底。
用法：python scripts/gen_catalog_images.py
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_star_images as bsi  # noqa: E402

OUT = ROOT / "docs" / "assets" / "catalog"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    made = 0
    for tid, meta in bsi.TYPE_DEFS.items():
        src = os.path.join(bsi.GEN, "type_%s.png" % tid)
        if os.path.exists(src):
            rgb = bsi.cutout_rep(src)
        else:
            from PIL import Image
            import numpy as np
            # 纯程序化兜底盘（基色 + 颗粒），与精档同口径
            rng = np.random.default_rng(abs(hash(tid)) % (2 ** 32))
            rgb = bsi.fallback_disk(meta["fallback"], int(rng.integers(0, 2 ** 31)))
        from PIL import Image
        Image.fromarray(bsi.rgba_out(rgb), "RGBA").save(
            OUT / (tid + ".webp"), "WEBP", quality=88)
        made += 1
    print("目录级共享示意图：%d 张 → %s" % (made, OUT.relative_to(ROOT)))


if __name__ == "__main__":
    main()
