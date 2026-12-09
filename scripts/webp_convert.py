"""把 docs/assets 根目录剩余 jpg 转成 WebP，并更新所有 .md 引用。

用法：
    python scripts/webp_convert.py --dry-run  # 只盘点，不落盘
    python scripts/webp_convert.py            # 执行转换 + 改引用
    git rm docs/assets/*.jpg                  # 验证通过后清理原 jpg

注意：脚本只处理 docs/assets 根目录的 jpg（文章封面/正文插图），
不碰 planets/ 与 catalog/（已是 WebP）。原 jpg 不自动删除。
"""
from __future__ import annotations

import argparse
import shutil
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "docs" / "assets"
MD_DIRS = [ROOT / "docs", ROOT / "articles"]
QUALITY = 85
METHOD = 6


def collect_jpgs() -> list[Path]:
    return sorted(ASSETS.glob("*.jpg"), key=lambda p: p.name.lower())


def update_refs(names: set[str], dry: bool) -> dict[str, int]:
    changed: dict[str, int] = {}
    for d in MD_DIRS:
        if not d.exists():
            continue
        for md in d.rglob("*.md"):
            txt = md.read_text(encoding="utf-8")
            new = txt
            for name in names:
                new = new.replace(name + ".jpg", name + ".webp")
            if new != txt:
                changed[str(md.relative_to(ROOT))] = txt.count(".jpg") - new.count(".jpg")
                if not dry:
                    md.write_text(new, encoding="utf-8")
    return changed


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    jpgs = collect_jpgs()
    if not jpgs:
        print("无 jpg 待转换")
        return
    print(f"待转换 {len(jpgs)} 张")
    names = {p.stem for p in jpgs}
    before = after = 0
    for p in jpgs:
        before += p.stat().st_size
        target = p.with_suffix(".webp")
        if not args.dry_run:
            if target.exists():
                # 已转换过，跳过覆盖（幂等）；体积按现有 webp 统计
                pass
            else:
                with Image.open(p) as im:
                    im.save(target, "WEBP", quality=QUALITY, method=METHOD)
        if target.exists():
            after += target.stat().st_size
            ratio = target.stat().st_size / p.stat().st_size
            print(f"  {p.name:22} {p.stat().st_size//1024:5}KB -> webp {target.stat().st_size//1024:4}KB ({ratio:.0%})")
        else:
            print(f"  {p.name:22} DRY-RUN")

    changed = update_refs(names, args.dry_run)
    print(f"\n引用更新 {len(changed)} 个 md 文件:")
    for f, n in sorted(changed.items()):
        print(f"  {f} (-{n} jpg)")
    print(f"\n体积 {before/1024/1024:.2f}MB -> {after/1024/1024:.2f}MB (省 {1-after/before:.0%})")
    if args.dry_run:
        print("dry-run，未落盘")
    else:
        print("原 jpg 保留，验证通过后运行清理步骤删除")


if __name__ == "__main__":
    main()
