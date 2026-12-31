#!/usr/bin/env python3
"""
apply_missing_types.py

Reads the CSV produced by export_missing_types.py and sets
consumable_type on the matching entries in printers.json.

Only "toner" and "drum" are accepted in the suggested_type column;
blank rows are skipped.

Usage:
    python apply_missing_types.py                       # dry-run
    python apply_missing_types.py --apply
    python apply_missing_types.py types_review.csv --apply
"""

import csv
import json
import sys
from pathlib import Path

DEFAULT_JSON = "printers.json"
DEFAULT_CSV  = "type_review.csv"

VALID_TYPES = {"toner", "drum"}


def _clean(s):
    if s is None:
        return ""
    return (s.replace("\ufeff", "")
             .replace("\u00a0", " ")
             .replace("\u200b", "")
             .strip())


def load_csv(path):
    text = None
    used_enc = None
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            with open(path, "r", encoding=enc, newline="") as f:
                text = f.read()
            used_enc = enc
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise RuntimeError(f"Could not decode {path}")
    print(f"  (decoded CSV as {used_enc})")

    first = text.splitlines()[0] if text else ""
    delim = "\t" if "\t" in first else ","
    reader = csv.reader(text.splitlines(), delimiter=delim)
    try:
        headers = [_clean(h) for h in next(reader)]
    except StopIteration:
        return {}

    part_idx = type_idx = None
    for i, h in enumerate(headers):
        hl = h.lower()
        if "part" in hl and "number" in hl:
            part_idx = i
        elif "suggest" in hl and "type" in hl:
            type_idx = i

    if part_idx is None or type_idx is None:
        print(f"  ⚠️  could not find part_number / suggested_type in {headers}")
        return {}

    mapping = {}
    for cells in reader:
        if len(cells) <= max(part_idx, type_idx):
            continue
        part = _clean(cells[part_idx])
        typ  = _clean(cells[type_idx]).lower()
        if not part or not typ:
            continue
        if typ not in VALID_TYPES:
            print(f"  ⚠️  skipping {part}: invalid type {typ!r}")
            continue
        mapping[part] = typ
    return mapping


def main():
    args = sys.argv[1:]
    dry_run = "--apply" not in args
    args = [a for a in args if a != "--apply"]
    csv_path  = args[0] if len(args) >= 1 else DEFAULT_CSV
    json_path = args[1] if len(args) >= 2 else DEFAULT_JSON

    if not Path(csv_path).exists():
        print(f"❌ CSV not found: {csv_path}")
        return 1
    if not Path(json_path).exists():
        print(f"❌ JSON not found: {json_path}")
        return 1

    mapping = load_csv(csv_path)
    print(f"Loaded {len(mapping)} suggested type(s) from CSV")
    print()

    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    filled = 0
    already = 0
    unmatched = set(mapping)

    for pm in data.get("printer_models", []):
        for c in pm.get("consumables", []):
            part = (c.get("part_number") or "").strip()
            if part not in mapping:
                continue
            unmatched.discard(part)

            current = (c.get("consumable_type") or "").strip().lower()
            if current:
                already += 1
                continue

            new_type = mapping[part]
            if not dry_run:
                c["consumable_type"] = new_type
            filled += 1
            print(f"{'WILL ' if dry_run else ''}set  {part:20s} -> {new_type}   "
                  f"[{pm.get('model','')[:50]}]")

    if not dry_run and filled:
        tmp = json_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4, ensure_ascii=False)
        Path(tmp).replace(json_path)

    print()
    print(f"{'[DRY RUN] ' if dry_run else ''}Summary:")
    print(f"  filled:            {filled}")
    print(f"  already had type:  {already}")
    print(f"  CSV parts not in JSON: {len(unmatched)}")
    for p in list(unmatched)[:10]:
        print(f"      {p}")

    if dry_run and filled:
        print("\nRe-run with --apply to write changes.")
    return 0


if __name__ == "__main__":
    sys.exit(main())