#!/usr/bin/env python3
"""
export_missing_types.py

Finds every consumable in printers.json whose consumable_type is empty,
and writes them to a CSV for manual review.

The CSV has these columns:
    part_number, model, current_color, yield, region_zone, suggested_type

Fill the suggested_type column with "toner" or "drum" (anything else is
rejected on import), then run apply_missing_types.py to merge them back.

Usage:
    python export_missing_types.py
    python export_missing_types.py printers.json types_review.csv
"""

import csv
import json
import sys
from pathlib import Path

DEFAULT_JSON = "printers.json"
DEFAULT_CSV  = "type_review.csv"


def main():
    args = sys.argv[1:]
    json_path = args[0] if len(args) >= 1 else DEFAULT_JSON
    csv_path  = args[1] if len(args) >= 2 else DEFAULT_CSV

    if not Path(json_path).exists():
        print(f"❌ JSON not found: {json_path}")
        return 1

    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    rows = []
    total = 0
    blank = 0

    for pm in data.get("printer_models", []):
        model = pm.get("model", "")
        for c in pm.get("consumables", []):
            total += 1
            if (c.get("consumable_type") or "").strip():
                continue
            blank += 1
            rows.append({
                "part_number":    (c.get("part_number") or "").strip(),
                "model":          model,
                "current_color":  (c.get("color") or "").strip(),
                "yield":          (c.get("yield") or "").strip(),
                "region_zone":    (c.get("region_zone") or "").strip(),
                "suggested_type": "",   # <- fill this in
            })

    with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=[
            "part_number", "model", "current_color",
            "yield", "region_zone", "suggested_type",
        ])
        writer.writeheader()
        writer.writerows(rows)

    print(f"Scanned {total} consumable(s) across "
          f"{len(data.get('printer_models', []))} model(s).")
    print(f"Found {blank} with empty consumable_type.")
    print(f"Wrote {csv_path}")
    print()
    print("Next steps:")
    print("  1. Open the CSV in a spreadsheet.")
    print("  2. Fill the 'suggested_type' column with 'toner' or 'drum'.")
    print("  3. Save (keep UTF-8 encoding).")
    print("  4. Run: python apply_missing_types.py", csv_path)
    print()
    print("Tips for guessing type:")
    print("  - color DRUM              -> drum")
    print("  - part starts with 013R   -> drum")
    print("  - color K/C/M/Y/MONO/etc  -> toner (but check yield)")
    print("  - yield > 50,000 + part CT35xxxx -> drum")
    print("  - yield < 50,000 + part CT20xxxx -> toner")
    return 0


if __name__ == "__main__":
    sys.exit(main())