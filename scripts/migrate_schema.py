"""schema 收敛迁移：删僵尸字段 srcs，口径变体收进 physical.variants。

幂等：重复执行无变化。
用法：python scripts/migrate_schema.py [--dry-run]

迁移规则：
  - srcs                   → 删除（76 条僵尸，真正来源是 sources）
  - albedo_geometric       → 主值缺失时提升为 albedo，否则删除（90/94 与主值重复）
  - albedo_bond            → variants.albedo_bond
  - mean_temp_c_bb         → variants.effective_temp_c（有效温度，物理定义不同）
  - mean_temp_c_surface    → variants.surface_temp_c
"""

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASTRO = ROOT / "docs/data/astro.json"
DRY = "--dry-run" in sys.argv

data = json.loads(ASTRO.read_text(encoding="utf-8"))
changes = Counter()

for o in data["objects"]:
    ph = o.get("physical") or {}

    # P1：僵尸字段
    if o.pop("srcs", None) is not None:
        changes["del_srcs"] += 1

    # geometric albedo：主值缺失则提升，否则删除（冗余）
    ag = ph.pop("albedo_geometric", None)
    if ag is not None:
        if ph.get("albedo") is None:
            ph["albedo"] = ag
            changes["promote_geometric_to_albedo"] += 1
        else:
            changes["del_albedo_geometric_dup"] += 1

    # 口径变体 → variants
    variants = ph.get("variants") or {}
    for old, new in (("albedo_bond", "albedo_bond"),
                     ("mean_temp_c_bb", "effective_temp_c"),
                     ("mean_temp_c_surface", "surface_temp_c")):
        v = ph.pop(old, None)
        if v is not None and new not in variants:
            variants[new] = v
            changes[f"move_{old}"] += 1
    if variants:
        ph["variants"] = variants

    if ph:
        o["physical"] = ph

print("变更统计:")
for k, v in sorted(changes.items()):
    print(f"  {k:34} {v}")
print(f"  总计 {sum(changes.values())} 处")

if not DRY and changes:
    ASTRO.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("astro.json 已写入")
elif DRY:
    print("[dry-run] 未写盘")
else:
    print("无变化，跳过写盘")
