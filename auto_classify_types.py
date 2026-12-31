#!/usr/bin/env python3
"""
auto_classify_types.py  (v2 — more aggressive, fewer blanks)

Reads type_review.csv, applies classification rules, writes type_review_auto.csv.

Rules (in order):
  006R  -> toner         (Xerox consumable numbering)
  013R  -> drum
  101R  -> drum
  106R  -> toner
  108R  -> drum
  109R  -> toner
  113R  -> toner
  PR-L  -> toner         (NEC rebrand)
  LB    -> toner         (Fujitsu rebrand)
  676K  -> toner
  CWAA  -> toner if yield < 20K, else blank
  CT20  -> drum if yield > 200K, else toner (default; blanks only on unknown yield)
  CT35  -> toner if yield < 25K, drum if yield > 100K, else blank
  everything else  -> blank (manual review)

Usage:
    python auto_classify_types.py
    python auto_classify_types.py type_review.csv type_review_auto.csv
"""

import csv
import re
import sys
from pathlib import Path

DEFAULT_IN  = "type_review.csv"
DEFAULT_OUT = "type_review_auto.csv"


def _clean(s):
    if s is None:
        return ""
    return (s.replace("\ufeff", "")
             .replace("\u00a0", " ")
             .replace("\u200b", "")
             .strip())


def parse_yield(s):
    if not s:
        return None
    digits = re.sub(r"[^0-9]", "", str(s))
    return int(digits) if digits else None


def classify(part_number, yield_val):
    part = (part_number or "").strip().upper()

    # Exact-prefix matches (highest confidence)
    if part.startswith("006R"):
        return "toner", "rule: 006R prefix"
    if part.startswith("013R"):
        return "drum", "rule: 013R prefix"
    if part.startswith("101R"):
        return "drum", "rule: 101R prefix"
    if part.startswith("106R"):
        return "toner", "rule: 106R prefix"
    if part.startswith("108R"):
        return "drum", "rule: 108R prefix"
    if part.startswith("109R"):
        return "toner", "rule: 109R prefix"
    if part.startswith("113R"):
        return "toner", "rule: 113R prefix"
    if part.startswith("PR-L"):
        return "toner", "rule: PR-L prefix (NEC)"
    if part.startswith("LB"):
        return "toner", "rule: LB prefix (Fujitsu)"
    if part.startswith("676K"):
        return "toner", "rule: 676K prefix"

    # CWAA — low-end Phaser toner if yield < 20K
    if part.startswith("CWAA"):
        if yield_val is not None and yield_val < 20_000:
            return "toner", f"CWAA + yield {yield_val} < 20K (toner)"
        return "", f"CWAA + yield {yield_val} (verify)"

    # CT20 — toner except very high yield
    if part.startswith("CT20"):
        if yield_val is None:
            return "toner", "rule: CT20 default (yield unknown)"
        if yield_val > 200_000:
            return "drum", f"CT20 + yield {yield_val} > 200K (drum)"
        return "toner", f"CT20 + yield {yield_val} <= 200K (toner)"

    # CT35 — split by yield
    if part.startswith("CT35"):
        if yield_val is None:
            return "", "CT35 but yield unknown"
        if yield_val < 25_000:
            return "toner", f"CT35 + yield {yield_val} < 25K (toner)"
        if yield_val > 100_000:
            return "drum", f"CT35 + yield {yield_val} > 100K (drum)"
        return "", f"CT35 + yield {yield_val} in 25K-100K (verify)"

    # Unrecognized
    return "", "unrecognized prefix"


def main():
    args = sys.argv[1:]
    in_path  = args[0] if len(args) >= 1 else DEFAULT_IN
    out_path = args[1] if len(args) >= 2 else DEFAULT_OUT

    if not Path(in_path).exists():
        print(f"❌ Input file not found: {in_path}")
        return 1

    # Load CSV
    text = None
    used_enc = None
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            with open(in_path, "r", encoding=enc, newline="") as f:
                text = f.read()
            used_enc = enc
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise RuntimeError(f"Could not decode {in_path}")
    print(f"Decoded input as {used_enc}")

    first = text.splitlines()[0] if text else ""
    delim = "\t" if "\t" in first else ","
    reader = csv.reader(text.splitlines(), delimiter=delim)
    try:
        headers = [_clean(h) for h in next(reader)]
    except StopIteration:
        print("❌ Empty CSV")
        return 1

    idx = {}
    for i, h in enumerate(headers):
        hl = h.lower()
        if "part" in hl and "number" in hl:
            idx["part"] = i
        elif "yield" in hl:
            idx["yield"] = i
        elif "suggest" in hl and "type" in hl:
            idx["suggest"] = i

    if "part" not in idx:
        print(f"❌ Could not find part_number column in {headers}")
        return 1

    rows_out = []
    stats = {"toner": 0, "drum": 0, "blank": 0}
    unmatched = 0

    for cells in reader:
        if not cells or len(cells) <= idx["part"]:
            continue
        part = _clean(cells[idx["part"]])
        if not part:
            continue

        yv = parse_yield(_clean(cells[idx["yield"]])) if "yield" in idx else None
        suggested, reason = classify(part, yv)
        stats[suggested if suggested else "blank"] += 1

        row = {h: _clean(cells[i]) if i < len(cells) else ""
               for i, h in enumerate(headers)}
        row["suggested_type"] = suggested
        row["review_reason"]  = reason
        rows_out.append(row)

    out_headers = list(headers)
    if "suggested_type" not in [h.lower() for h in out_headers]:
        out_headers.append("suggested_type")
    if "review_reason" not in [h.lower() for h in out_headers]:
        out_headers.append("review_reason")

    lower_map = {h.lower(): h for h in out_headers}
    for r in rows_out:
        r[lower_map["suggested_type"]] = r.pop("suggested_type", "")
        r[lower_map["review_reason"]]  = r.pop("review_reason", "")

    with open(out_path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=out_headers)
        w.writeheader()
        w.writerows(rows_out)

    print(f"\nWrote {out_path}")
    print(f"  filled toner:   {stats['toner']}")
    print(f"  filled drum:    {stats['drum']}")
    print(f"  left blank:     {stats['blank']}")
    print(f"  total rows:     {len(rows_out)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())