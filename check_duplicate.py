#!/usr/bin/env python3
"""
check_duplicate_parts.py

Scans printers.json for duplicate part numbers and classifies them:

  A. Same part_number + same model + same color          -> LIKELY DUPLICATE
  B. Same part_number + same model + different colors    -> shared-SKU (OK)
  C. Same part_number + different models                 -> cross-model (OK)
  D. Duplicate part_number with conflicting yield/type   -> NEEDS REVIEW

Usage:
    python check_duplicate_parts.py
    python check_duplicate_parts.py printers.json
"""

import json
import sys
from collections import defaultdict
from pathlib import Path

DEFAULT_JSON = "printers.json"


def main():
    args = sys.argv[1:]
    json_path = args[0] if args else DEFAULT_JSON

    if not Path(json_path).exists():
        print(f"❌ File not found: {json_path}")
        return 1

    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    # Collect every consumable with its parent model
    entries = []
    for pm in data.get("printer_models", []):
        model = pm.get("model", "").strip()
        for c in pm.get("consumables", []):
            entries.append({
                "part":     (c.get("part_number") or "").strip(),
                "model":    model,
                "color":    (c.get("color") or "").strip(),
                "type":     (c.get("consumable_type") or "").strip(),
                "yield":    (c.get("yield") or "").strip(),
                "region":   (c.get("region_zone") or "").strip(),
                "metered":  (c.get("metered_sold") or "").strip(),
            })

    # Group by part_number
    by_part = defaultdict(list)
    for e in entries:
        if e["part"]:
            by_part[e["part"]].append(e)

    # Classify each group
    case_A = []   # same part + model + color
    case_B = []   # same part + model, different color
    case_C = []   # same part, different models
    case_D = []   # same part with conflicting type/yield/etc.

    for part, group in sorted(by_part.items()):
        if len(group) < 2:
            continue

        models  = {e["model"]  for e in group}
        colors  = {e["color"]  for e in group}
        types   = {e["type"]   for e in group if e["type"]}
        yields  = {e["yield"]  for e in group if e["yield"]}

        # Case D first — conflicting values that can't all be right
        if len(types) > 1 or len(yields) > 1:
            case_D.append((part, group))
            continue

        # Case A — same model + same color (potential real duplicate)
        seen = set()
        for e in group:
            key = (e["model"], e["color"])
            if key in seen:
                case_A.append((part, group))
                break
            seen.add(key)
        else:
            # Case B or C
            if len(models) > 1:
                case_C.append((part, group))
            elif len(models) == 1 and len(colors) > 1:
                case_B.append((part, group))

    # ---- Report ----
    print(f"Scanned {len(entries)} consumable(s) across "
          f"{len(data.get('printer_models', []))} model(s)")
    print(f"Unique part numbers: {len(by_part)}")
    print(f"Duplicate part numbers: {sum(1 for g in by_part.values() if len(g) > 1)}")
    print()

    print(f"🔴 Case A — same part + same model + same color "
          f"(likely true duplicates): {len(case_A)}")
    for part, group in case_A:
        print(f"    {part}")
        for e in group:
            print(f"      model={e['model'][:60]}  color={e['color']}  "
                  f"type={e['type']}  yield={e['yield']}")

    print()
    print(f"⚠️  Case D — conflicting type or yield (needs manual review): "
          f"{len(case_D)}")
    for part, group in case_D:
        print(f"    {part}")
        for e in group:
            print(f"      model={e['model'][:60]}  color={e['color']}  "
                  f"type={e['type']}  yield={e['yield']}")

    print()
    print(f"ℹ️  Case B — same part + same model + different colors "
          f"(shared-SKU, likely OK): {len(case_B)}")
    for part, group in case_B[:10]:
        print(f"    {part}  colors={sorted({e['color'] for e in group})}")

    print()
    print(f"ℹ️  Case C — same part across different models "
          f"(cross-model, likely OK): {len(case_C)}")
    for part, group in case_C[:10]:
        models = sorted({e["model"] for e in group})
        print(f"    {part}  models={len(models)}")

    # Summary
    print()
    print("=" * 60)
    print(f"Total flagged for action (Case A + Case D): "
          f"{len(case_A) + len(case_D)}")
    if len(case_A) + len(case_D) == 0:
        print("✅ No problematic duplicates found.")
    else:
        print("→ Review the flagged entries above.")

    return 0


if __name__ == "__main__":
    sys.exit(main())