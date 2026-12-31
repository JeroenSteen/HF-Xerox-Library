#!/usr/bin/env python3
"""
Xerox Consumables Library - Terminal/CMD Interface
Search and manage Xerox printer consumables data.
Uses the nested printer_models JSON structure natively.
"""

import json
import sys
import re
from pathlib import Path
import argparse
from collections import defaultdict

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

DATA_FILE = "printers.json"

# ---------------------------------------------------------------------------
# ANSI styling
# ---------------------------------------------------------------------------

RESET = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"
ITALIC = "\033[3m"
UNDERLINE = "\033[4m"

FG = {
    "black":   "\033[30m",
    "red":     "\033[31m",
    "green":   "\033[32m",
    "yellow":  "\033[33m",
    "blue":    "\033[34m",
    "magenta": "\033[35m",
    "cyan":    "\033[36m",
    "white":   "\033[37m",
    "grey":    "\033[90m",
    "bright_red":     "\033[91m",
    "bright_green":   "\033[92m",
    "bright_yellow":  "\033[93m",
    "bright_blue":    "\033[94m",
    "bright_magenta": "\033[95m",
    "bright_cyan":    "\033[96m",
    "bright_white":   "\033[97m",
}

_ANSI_RE = re.compile(r"\033\[[0-9;]*m")


def style(text, *codes):
    return "".join(codes) + str(text) + RESET


def _visible_len(s):
    return len(_ANSI_RE.sub("", s))


# ---------------------------------------------------------------------------
# Color convention map
# code -> (display_name, ansi_codes_tuple, swatch_char)
# ---------------------------------------------------------------------------

COLOR_STYLES = {
    # Blacks
    "K":          ("Black",            (FG["grey"],),                              "●"),
    "PHK":        ("Black - Photo",    (FG["grey"],),                              "●"),
    "KUV":        ("Black - UV",       (FG["grey"],),                              "●"),
    "K DYE":      ("Black - Dye",      (FG["grey"],),                              "●"),
    "MK":         ("Black - Matte",    (FG["grey"],),                              "●"),
    "K PIGMENT":  ("Black - Pigment",  (FG["grey"],),                              "●"),
    # Blues
    "BL":         ("Blue",             (FG["blue"],),                              "●"),
    # Generic color markers
    "COL":        ("Color",            (BOLD, FG["cyan"]),                         "◆"),
    "TRI-COL":    ("Color - Tri",      (BOLD, FG["cyan"], FG["magenta"]),          "◆"),
    "FC-COL":     ("Color - Full",     (BOLD, FG["cyan"], FG["magenta"]),          "◆"),
    # Cyans
    "C":          ("Cyan",             (FG["cyan"],),                              "●"),
    "LTC":        ("Cyan - Light",     (FG["cyan"], DIM),                          "○"),
    "PHC":        ("Cyan - Photo",     (FG["bright_cyan"],),                       "●"),
    "CUV":        ("Cyan - UV",        (FG["cyan"], ITALIC),                       "●"),
    "LTC UV":     ("Cyan - Light - UV",(FG["cyan"], DIM, ITALIC),                  "○"),
    "C DYE":      ("Cyan - Dye",       (FG["cyan"], DIM),                          "●"),
    # Drum
    "DRUM":       ("Drum",             (FG["bright_white"], DIM),                  "⚙"),
    # Golds / grays
    "GD":         ("Gold",             (FG["bright_yellow"],),                     "●"),
    "GY":         ("Gray",             (FG["grey"],),                              "●"),
    "LTGY":       ("Gray - Light",     (FG["grey"], DIM),                          "○"),
    "PHGY":       ("Gray - Photo",     (FG["bright_white"],),                      "●"),
    # Greens
    "GN":         ("Green",            (FG["green"],),                             "●"),
    # Magentas
    "M":          ("Magenta",          (FG["magenta"],),                           "●"),
    "LTMA":       ("Magenta - Light",  (FG["magenta"], DIM),                       "○"),
    "PHMA":       ("Magenta - Photo",  (FG["bright_magenta"],),                    "●"),
    "MA UV":      ("Magenta - UV",     (FG["magenta"], ITALIC),                    "●"),
    "LTMA UV":    ("Magenta - Light - UV",(FG["magenta"], DIM, ITALIC),            "○"),
    "MA DYE":     ("Magenta - Dye",    (FG["magenta"], DIM),                       "●"),
    # Mono
    "MONO":       ("Mono",             (),                                         "●"),
    # Reds
    "R":          ("Red",              (FG["red"],),                               "●"),
    # Silvers / transparent / white
    "SV":         ("Silver",           (FG["bright_white"],),                      "●"),
    "T":          ("Transparent",      (DIM,),                                     "○"),
    "W":          ("White",            (FG["bright_white"],),                      "●"),
    # Yellows
    "Y":          ("Yellow",           (FG["bright_yellow"],),                     "●"),
    "Y UV":       ("Yellow - UV",      (FG["bright_yellow"], ITALIC),              "●"),
    "Y DYE":      ("Yellow - Dye",     (FG["bright_yellow"], DIM),                 "●"),
}

COLOR_ALIASES = {
    "BLACK":    "K",
    "CYAN":     "C",
    "MAGENTA":  "M",
    "YELLOW":   "Y",
    "GOLD":     "GD",
    "GND":      "GD",
    "GRAY":     "GY",
    "GREY":     "GY",
    "GREEN":    "GN",
    "RED":      "R",
    "WHITE":    "W",
    "SILVER":   "SV",
    "BLUE":     "BL",
    "MONOCHROME": "MONO",
}


def resolve_color(code):
    if not code:
        return ""
    key = str(code).strip().upper()
    if key in COLOR_STYLES:
        return key
    if key in COLOR_ALIASES:
        return COLOR_ALIASES[key]
    return key


def color_style(code):
    key = resolve_color(code)
    if key in COLOR_STYLES:
        return COLOR_STYLES[key]
    return (str(code), (), "●")


def color_swatch(code, width=0):
    """Colored '● CODE' string; padded to `width` visible chars if given."""
    if not code:
        return f"{'–':<{width}}" if width else "–"
    display_name, codes, swatch = color_style(code)
    key = resolve_color(code)
    painted = "".join(codes) + f"{swatch} {key}" + RESET
    if width:
        visible = 1 + 1 + len(key)
        pad = max(0, width - visible)
        return painted + " " * pad
    return painted


# ---------------------------------------------------------------------------
# Region convention map
# ---------------------------------------------------------------------------

REGION_NAMES = {
    "AP":     "Asia-Pacific",
    "ANZ":    "Australia/New Zealand",
    "BRAZIL": "Brazil",
    "CHINA":  "China",
    "EE":     "Eastern Europe",
    "EU":     "Europe",
    "JP":     "Japan",
    "KOREA":  "Korea",
    "LA":     "Latin America",
    "MEA":    "Middle East/Africa",
    "NA":     "North America",
    "SEA":    "South East Asia",
    # extra codes seen in the data
    "WW":     "World Wide",
    "ESG":    "ESG",
    "DMO":    "DMO",
    "CHN":    "China",
    "JPN":    "Japan",
    "KOR":    "Korea",
    "AUS":    "Australia",
    "SA":     "South America",
    "METERED": "Metered",
    "EX JPN": "Ex. Japan",
    "EX. JPN": "Ex. Japan",
    "CN//JPN": "China / Japan",
    "NA/W.EU": "NA / West EU",
    "NA/ESG": "NA / ESG",
    "SA/E.EU": "SA / East EU",
    "NA/W.EU/SA/E.EU": "NA / West EU / SA / East EU",
    "ASIA":   "Asia",
}


def region_display(code):
    if not code:
        return ""
    key = str(code).strip()
    name = REGION_NAMES.get(key.upper())
    if name and name.upper() != key.upper():
        return f"{key} ({name})"
    return key


# ---------------------------------------------------------------------------
# Ordering configuration
# ---------------------------------------------------------------------------

# Lower-rank items sort first.
# Reorder these tuples to change which groups/rows float to the top.
MODEL_SORT_PRIORITY = ("metered", "region", "color", "part")
ROW_SORT_PRIORITY   = ("metered", "region", "color", "part")

METERED_RANK = {
    "sold":    0,
    "metered": 1,
    "":        2,
    "n/a":     2,
}

COLOR_RANK = {
    "K": 0, "PHK": 1, "KUV": 2, "K DYE": 3, "MK": 4, "K PIGMENT": 5,
    "C": 10, "LTC": 11, "PHC": 12, "CUV": 13, "LTC UV": 14, "C DYE": 15,
    "M": 20, "LTMA": 21, "PHMA": 22, "MA UV": 23, "LTMA UV": 24, "MA DYE": 25,
    "Y": 30, "Y UV": 31, "Y DYE": 32,
    "GD": 40, "SV": 41, "GY": 42, "LTGY": 43, "PHGY": 44,
    "GN": 50, "BL": 51, "R": 52, "W": 53, "T": 54,
    "COL": 60, "TRI-COL": 61, "FC-COL": 62,
    "DRUM": 70, "MONO": 71,
}


def _metered_key(c):
    m = (c.get("metered_sold") or "").strip().lower()
    return METERED_RANK.get(m, 99)


def _region_key(c):
    r = (c.get("region_zone") or "").strip()
    return (r == "", r.lower())


def _color_key(c):
    code = resolve_color(c.get("color") or "")
    if not code:
        return (999, "")
    return (COLOR_RANK.get(code, 500), code)


def _part_key(c):
    return (c.get("part_number") or "").lower()


def _row_sort_key(c):
    key_funcs = {
        "metered": _metered_key,
        "region":  _region_key,
        "color":   _color_key,
        "part":    _part_key,
    }
    return tuple(key_funcs[p](c) for p in ROW_SORT_PRIORITY)


def _model_sort_key(model, items):
    best_metered = min((_metered_key(c) for c in items), default=99)
    regions = sorted((c.get("region_zone") or "") for c in items
                     if c.get("region_zone"))
    best_region = regions[0].lower() if regions else "~"
    best_color = min((_color_key(c) for c in items), default=(999, ""))
    best_part = min((_part_key(c) for c in items), default=("",))

    values = {
        "metered": best_metered,
        "region":  best_region,
        "color":   best_color,
        "part":    best_part,
        "count":   -len(items),  # in case someone adds "count" to priority
    }
    return tuple(values[p] for p in MODEL_SORT_PRIORITY) + (model.lower(),)


# ---------------------------------------------------------------------------
# Data I/O (nested structure)
# ---------------------------------------------------------------------------

def empty_db():
    return {"printer_models": []}


def load_data():
    try:
        if not Path(DATA_FILE).exists():
            print(f"⚠️  Database file '{DATA_FILE}' not found.")
            print("   The application will work with an empty database.")
            return empty_db()

        with open(DATA_FILE, "r", encoding="utf-8") as f:
            raw = json.load(f)

        if not isinstance(raw, dict) or "printer_models" not in raw:
            print(f"❌ Error: '{DATA_FILE}' is not in the expected nested format "
                  f"(missing 'printer_models').")
            return empty_db()

        return raw
    except json.JSONDecodeError:
        print(f"❌ Error: '{DATA_FILE}' contains invalid JSON.")
        return empty_db()
    except Exception as e:
        print(f"❌ Error loading data: {e}")
        return empty_db()


def save_data(data):
    try:
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        return True
    except Exception as e:
        print(f"❌ Error saving data: {e}")
        return False


def iter_consumables(data):
    for pm in data.get("printer_models", []):
        for c in pm.get("consumables", []):
            yield pm, c


def total_consumables(data):
    return sum(len(pm.get("consumables", [])) for pm in data.get("printer_models", []))


def find_model_entry(data, model_name):
    for pm in data.get("printer_models", []):
        if pm.get("model", "") == model_name:
            return pm
    return None


# ---------------------------------------------------------------------------
# Yield parsing / formatting
# ---------------------------------------------------------------------------

def parse_yield_range(query):
    query = query.strip()
    if "-" in query and not query.startswith("-"):
        parts = query.split("-")
        if len(parts) == 2:
            try:
                return ("range", int(parts[0].strip()), int(parts[1].strip()))
            except ValueError:
                return None
    if query.startswith(">"):
        try:
            return ("greater", int(query[1:].strip()), None)
        except ValueError:
            return None
    if query.startswith("<"):
        try:
            return ("less", int(query[1:].strip()), None)
        except ValueError:
            return None
    try:
        return ("exact", int(query), None)
    except ValueError:
        return None


def format_yield(yield_str):
    if not yield_str or str(yield_str).lower() == "n/a":
        return "N/A"
    try:
        y = int(str(yield_str).replace(",", ""))
        if y >= 1_000_000:
            return f"{y/1_000_000:.1f}M"
        if y >= 1_000:
            return f"{y/1_000:.0f}K"
        return str(y)
    except (ValueError, TypeError):
        return str(yield_str)[:8]


# ---------------------------------------------------------------------------
# Search (single filter — used by interactive menu)
# ---------------------------------------------------------------------------

def search_data(search_type, query):
    data = load_data()
    results = []
    q = query.lower()

    for pm, c in iter_consumables(data):
        match = False

        if search_type == "model":
            match = q in pm.get("model", "").lower()

        elif search_type == "part":
            match = q in c.get("part_number", "").lower()

        elif search_type == "color":
            raw = (c.get("color") or "").lower()
            canon = resolve_color(c.get("color") or "").lower()
            disp = color_style(c.get("color") or "")[0].lower()
            match = q in raw or q == canon or q in disp

        elif search_type == "iot":
            match = q in pm.get("iot_codename", "").lower()

        elif search_type == "region":
            raw = (c.get("region_zone") or "").lower()
            tokens = [t.strip().upper() for t in (c.get("region_zone") or "").split("/")]
            names = [REGION_NAMES.get(t, "").lower() for t in tokens]
            match = (q in raw) or any(q in n for n in names if n)

        elif search_type == "consumable_type":
            match = q == (c.get("consumable_type") or "").lower()

        elif search_type == "chip_type":
            match = q in (pm.get("chip_type") or "").lower()

        elif search_type == "yield":
            spec = parse_yield_range(query)
            if spec and c.get("yield"):
                try:
                    val = int(str(c["yield"]).replace(",", ""))
                    op, a, b = spec
                    if op == "range" and a <= val <= b: match = True
                    elif op == "greater" and val > a: match = True
                    elif op == "less" and val < a: match = True
                    elif op == "exact" and val == a: match = True
                except (ValueError, TypeError):
                    pass

        if match:
            results.append((pm, c))
    return results


# ---------------------------------------------------------------------------
# Search (multi filter, AND-combined — used by CLI)
# ---------------------------------------------------------------------------

def search_data_multi(filters):
    data = load_data()
    if not filters:
        return []

    def match_one(pm, c, key, val):
        q = str(val).lower()
        if key == "model":
            return q in pm.get("model", "").lower()
        if key == "part":
            return q in c.get("part_number", "").lower()
        if key == "color":
            raw = (c.get("color") or "").lower()
            canon = resolve_color(c.get("color") or "").lower()
            disp = color_style(c.get("color") or "")[0].lower()
            return q in raw or q == canon or q in disp
        if key == "iot":
            return q in pm.get("iot_codename", "").lower()
        if key == "region":
            raw = (c.get("region_zone") or "").lower()
            tokens = [t.strip().upper() for t in (c.get("region_zone") or "").split("/")]
            names = [REGION_NAMES.get(t, "").lower() for t in tokens]
            return q in raw or any(q in n for n in names if n)
        if key == "consumable_type":
            return q == (c.get("consumable_type") or "").lower()
        if key == "chip_type":
            return q in (pm.get("chip_type") or "").lower()
        if key == "yield":
            spec = parse_yield_range(val)
            if not spec or not c.get("yield"):
                return False
            try:
                y = int(str(c["yield"]).replace(",", ""))
            except (ValueError, TypeError):
                return False
            op, a, b = spec
            if op == "range":   return a <= y <= b
            if op == "greater": return y > a
            if op == "less":    return y < a
            if op == "exact":   return y == a
            return False
        return False

    results = []
    for pm, c in iter_consumables(data):
        if all(match_one(pm, c, k, v) for k, v in filters.items()):
            results.append((pm, c))
    return results


# ---------------------------------------------------------------------------
# Display helpers (compact)
# ---------------------------------------------------------------------------

W_PART = 22
W_COLOR = 12
W_YIELD = 6
W_REGION = 16
W_METERED = 8
TABLE_WIDTH = 2 + W_PART + 3 + W_COLOR + 3 + W_YIELD + 3 + W_REGION + 3 + W_METERED + 2


def _rule(char="─"):
    return char * TABLE_WIDTH


def _cell(text, width):
    return f"{str(text)[:width]:<{width}}"


def display_results_clustered(results):
    if not results:
        print("No results found.")
        return

    print(f"\nFound {len(results)} result(s)")
    print(_rule("═"))

    # Group by model string
    model_groups = defaultdict(list)
    model_meta = {}
    for pm, c in results:
        model = pm.get("model", "Unknown Model").strip() or "Unknown Model"
        model_groups[model].append(c)
        model_meta[model] = pm

    # Sort models by configured priority
    sorted_models = sorted(
        model_groups.keys(),
        key=lambda m: _model_sort_key(m, model_groups[m])
    )

    for idx, model in enumerate(sorted_models, 1):
        items = model_groups[model]
        pm = model_meta[model]

        meta = []
        if pm.get("iot_codename"):
            meta.append(style(pm["iot_codename"], FG["bright_blue"]))
        if pm.get("chip_type"):
            meta.append(style(pm["chip_type"], FG["bright_magenta"]))
        meta.append(f"{len(items)} item" + ("s" if len(items) != 1 else ""))
        print()
        print(style(f"#{idx} ", BOLD, FG["bright_cyan"]) +
              style(model, BOLD) + "  " +
              style("· " + " · ".join(meta), FG["grey"]))

        ctypes = defaultdict(list)
        for c in items:
            ct = (c.get("consumable_type") or "").lower()
            ctypes[ct if ct in ("toner", "drum") else "other"].append(c)

        for ctype in ("toner", "drum", "other"):
            if not ctypes.get(ctype):
                continue
            group = ctypes[ctype]
            icon = {"toner": "🖨", "drum": "⚙", "other": "📦"}[ctype]
            print(style(f"  {icon} {ctype}s", FG["bright_cyan"]) +
                  style(f" ({len(group)})", FG["grey"]))

            print("  ┌" + "─" * (TABLE_WIDTH - 2) + "┐")
            print("  │ " +
                  f"{'Part':<{W_PART}} │ "
                  f"{'Color':<{W_COLOR}} │ "
                  f"{'Yield':<{W_YIELD}} │ "
                  f"{'Region':<{W_REGION}} │ "
                  f"{'Metered':<{W_METERED}} │")
            print("  ├" + "─" * (TABLE_WIDTH - 2) + "┤")

            # Rows sorted by configured priority
            for c in sorted(group, key=_row_sort_key):
                part = c.get("part_number", "N/A") or "N/A"
                col_raw = c.get("color", "") or ""
                yield_s = format_yield(c.get("yield", "N/A"))
                region_raw = c.get("region_zone", "") or ""
                metered = c.get("metered_sold", "N/A") or "N/A"

                part_cell = style(_cell(part, W_PART), FG["bright_blue"])
                col_cell = color_swatch(col_raw, width=W_COLOR) if col_raw \
                    else _cell("–", W_COLOR)
                yield_cell = _cell(yield_s, W_YIELD)
                region_cell = _cell(region_raw or "–", W_REGION)

                m_lower = metered.lower()
                if m_lower == "sold":
                    m_cell = style(_cell(metered, W_METERED), FG["bright_yellow"])
                elif m_lower == "metered":
                    m_cell = style(_cell(metered, W_METERED), FG["bright_magenta"])
                else:
                    m_cell = _cell(metered if metered != "N/A" else "–", W_METERED)

                print(f"  │ {part_cell} │ {col_cell} │ {yield_cell} │ "
                      f"{region_cell} │ {m_cell} │")

            print("  └" + "─" * (TABLE_WIDTH - 2) + "┘")

        # Compact summary
        summary_bits = []

        color_codes = [resolve_color(c.get("color", "") or "") for c in items]
        color_codes = [cc for cc in color_codes if cc]
        if color_codes:
            counts = defaultdict(int)
            for cc in color_codes:
                counts[cc] += 1
            parts = []
            for code, cnt in sorted(counts.items()):
                s = color_swatch(code)
                if cnt > 1:
                    s += f"×{cnt}"
                parts.append(s)
            summary_bits.append("🎨 " + "  ".join(parts))

        yields = []
        for c in items:
            if c.get("yield"):
                try:
                    yields.append(int(str(c["yield"]).replace(",", "")))
                except (ValueError, TypeError):
                    pass
        if yields:
            lo, hi = min(yields), max(yields)
            if lo == hi:
                summary_bits.append(f"📊 {lo:,} pages")
            else:
                summary_bits.append(f"📊 {lo:,} – {hi:,} pages")

        region_codes = [c.get("region_zone") for c in items if c.get("region_zone")]
        if region_codes:
            reg_counts = defaultdict(int)
            for r in region_codes:
                reg_counts[r] += 1
            parts = [f"{r}" + (f"×{n}" if n > 1 else "")
                     for r, n in sorted(reg_counts.items())]
            summary_bits.append("🌍 " + "  ".join(parts))

        if summary_bits:
            print(style("  " + "  ".join(summary_bits), FG["grey"]))


def display_results_simple(results):
    """Compact card view for part / color / IOT / region / yield searches."""
    if not results:
        print("No results found.")
        return

    print(f"\nFound {len(results)} result(s)")
    print(_rule("═"))

    for idx, (pm, c) in enumerate(results, 1):
        print()
        part = c.get("part_number", "N/A") or "N/A"
        print(style(f"#{idx} ", BOLD, FG["bright_cyan"]) +
              style(part, BOLD, FG["bright_blue"]) +
              style("  · " + (pm.get("model", "N/A") or "N/A"), FG["grey"]))

        bits = []
        col_raw = c.get("color", "") or ""
        if col_raw:
            bits.append(color_swatch(col_raw))
        ct = c.get("consumable_type", "") or ""
        if ct:
            bits.append(style(ct.lower(), FG["cyan"]))
        y = format_yield(c.get("yield", ""))
        if y and y != "N/A":
            bits.append(style(f"{y} pages", FG["bright_yellow"]))
        r = c.get("region_zone", "") or ""
        if r:
            bits.append(style(region_display(r), FG["bright_green"]))
        m = c.get("metered_sold", "") or ""
        if m:
            m_style = (FG["bright_yellow"] if m.lower() == "sold"
                       else FG["bright_magenta"] if m.lower() == "metered" else "")
            bits.append(style(m, m_style))
        if pm.get("iot_codename"):
            bits.append(style(f"iot:{pm['iot_codename']}", FG["bright_blue"]))
        if pm.get("chip_type"):
            bits.append(style(f"chip:{pm['chip_type']}", FG["bright_magenta"]))

        if bits:
            print("   " + style("  ·  ", FG["grey"]).join(bits))


# ---------------------------------------------------------------------------
# Add / import / export / list / stats
# ---------------------------------------------------------------------------

def add_item():
    print("\n➕ Add New Consumable Item")
    print("=" * 40)

    model = input("Printer Model: ").strip()
    iot = input("IOT Codename (optional): ").strip()
    chip = input("Chip Type (optional): ").strip()

    consumable = {
        "part_number": input("Part Number: ").strip(),
        "color": input("Color code (K/C/M/Y/GD/GND/...): ").strip(),
        "consumable_type": input("Consumable Type (toner/drum): ").strip(),
        "yield": input("Yield (pages, optional): ").strip(),
        "region_zone": input("Region/Zone code (AP/NA/EU/...): ").strip(),
        "metered_sold": input("Metered/Sold (optional): ").strip(),
    }

    if consumable["color"]:
        upper = consumable["color"].upper()
        for code, (disp, _, _) in COLOR_STYLES.items():
            if disp.upper() == upper:
                consumable["color"] = code
                break
        else:
            consumable["color"] = resolve_color(consumable["color"])

    data = load_data()
    pm = find_model_entry(data, model)
    if pm is None:
        pm = {"model": model, "iot_codename": iot, "chip_type": chip, "consumables": []}
        data["printer_models"].append(pm)
    else:
        if iot and not pm.get("iot_codename"):
            pm["iot_codename"] = iot
        if chip and not pm.get("chip_type"):
            pm["chip_type"] = chip

    pm["consumables"].append(consumable)

    if save_data(data):
        print(f"\n✅ Item '{consumable['part_number']}' added under model '{model}'.")
    else:
        print(f"\n❌ Failed to save item '{consumable['part_number']}'.")


def list_all():
    data = load_data()
    models = data.get("printer_models", [])
    if not models:
        print("No items in database.")
        return

    print(f"\n{len(models)} models · {total_consumables(data)} consumables")
    print(_rule("═"))

    page_size = 8
    sorted_models = sorted(models, key=lambda m: m.get("model", ""))
    total_pages = (len(sorted_models) + page_size - 1) // page_size

    for page in range(total_pages):
        chunk = sorted_models[page * page_size:(page + 1) * page_size]

        for pm in chunk:
            items = pm.get("consumables", [])
            toner = sum(1 for i in items if (i.get("consumable_type") or "").lower() == "toner")
            drum = sum(1 for i in items if (i.get("consumable_type") or "").lower() == "drum")

            print(style("• ", FG["grey"]) + style(pm.get("model", "Unknown")[:70], BOLD))

            meta = []
            if pm.get("iot_codename"):
                meta.append(style(pm["iot_codename"], FG["bright_blue"]))
            if pm.get("chip_type"):
                meta.append(style(pm["chip_type"], FG["bright_magenta"]))
            if toner:
                meta.append(style(f"🖨 {toner}", FG["cyan"]))
            if drum:
                meta.append(style(f"⚙ {drum}", FG["bright_white"]))
            meta.append(style(f"{len(items)} total", FG["grey"]))

            color_set = sorted({resolve_color(i.get("color", "") or "")
                                for i in items if i.get("color")})
            if color_set:
                swatches = " ".join(color_swatch(c) for c in color_set[:6])
                more = f" +{len(color_set)-6}" if len(color_set) > 6 else ""
                meta.append(swatches + more)

            print("    " + "  ·  ".join(meta))

        if page < total_pages - 1:
            print()
            input(style(f"  page {page+1}/{total_pages} — Enter for next...",
                        FG["grey"]))


def import_from_text():
    print("\n📥 Import from Text Format")
    print("=" * 40)
    print("Paste your data (Ctrl+D or Ctrl+Z to finish):")
    print("Format: partnumber\\tcolor\\tprintermodel\\tconsumable_type\\tyield\\t"
          "region_zone\\tmetered_sold")
    print("-" * 40)

    lines = []
    try:
        while True:
            lines.append(input())
    except EOFError:
        pass

    data = load_data()
    imported = 0

    for line in lines:
        if not line.strip():
            continue
        parts = line.split("\t")
        if len(parts) < 3:
            continue
        model = parts[2].strip()
        consumable = {
            "part_number": parts[0].strip(),
            "color": parts[1].strip(),
            "consumable_type": parts[3].strip() if len(parts) > 3 else "",
            "yield": parts[4].strip() if len(parts) > 4 else "",
            "region_zone": parts[5].strip() if len(parts) > 5 else "",
            "metered_sold": parts[6].strip() if len(parts) > 6 else "",
        }
        if consumable["color"]:
            consumable["color"] = resolve_color(consumable["color"])

        pm = find_model_entry(data, model)
        if pm is None:
            pm = {"model": model, "iot_codename": "", "chip_type": "", "consumables": []}
            data["printer_models"].append(pm)
        pm["consumables"].append(consumable)
        imported += 1

    if save_data(data):
        print(f"\n✅ Imported {imported} consumable(s).")
    else:
        print("\n❌ Failed to save imported items.")


def export_to_json():
    data = load_data()
    if not data.get("printer_models"):
        print("No data to export.")
        return
    export_file = input("Enter export filename (default: xerox_export.json): ").strip() \
        or "xerox_export.json"
    if not export_file.endswith(".json"):
        export_file += ".json"
    try:
        with open(export_file, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        print(f"\n✅ Database exported to '{export_file}'.")
        print(f"   Models: {len(data['printer_models'])}   "
              f"Consumables: {total_consumables(data)}")
    except Exception as e:
        print(f"❌ Error exporting data: {e}")


def show_statistics():
    data = load_data()
    models = data.get("printer_models", [])
    if not models:
        print("Database is empty.")
        return

    colors = defaultdict(int)
    ctypes = defaultdict(int)
    regions = defaultdict(int)
    chips = defaultdict(int)
    iots = defaultdict(int)
    yields = []

    for pm, c in iter_consumables(data):
        colors[resolve_color(c.get("color", "") or "") or "—"] += 1
        ctypes[(c.get("consumable_type", "Unknown") or "Unknown").lower()] += 1
        if c.get("region_zone"):
            regions[c["region_zone"]] += 1
        if c.get("yield"):
            try:
                yields.append(int(str(c["yield"]).replace(",", "")))
            except (ValueError, TypeError):
                pass

    for pm in models:
        if pm.get("chip_type"):
            chips[pm["chip_type"]] += 1
        if pm.get("iot_codename"):
            iots[pm["iot_codename"]] += 1

    print("\n📊 DATABASE STATISTICS")
    print("═" * 50)
    print(f"  Models:            {len(models)}")
    print(f"  Total consumables: {total_consumables(data)}")
    print(f"  Unique regions:    {len(regions)}")
    print(f"  Unique chip types: {len(chips)}")
    print(f"  Unique IOT codes:  {len(iots)}")

    if yields:
        print(f"\n📊 YIELD")
        print("─" * 50)
        print(f"  avg {sum(yields)//len(yields):,}  ·  "
              f"min {min(yields):,}  ·  max {max(yields):,}")

    if colors:
        print(f"\n🎨 BY COLOR")
        print("─" * 50)
        for code, cnt in sorted(colors.items(), key=lambda kv: (-kv[1], kv[0])):
            if code == "—":
                print(f"  {'–':<20} {cnt}")
            else:
                print(f"  {color_swatch(code)}  {color_style(code)[0]:<25} {cnt}")

    if ctypes:
        print(f"\n🔧 BY TYPE")
        print("─" * 50)
        for ct, cnt in sorted(ctypes.items()):
            print(f"  {ct.title():<15} {cnt}")

    if regions:
        print(f"\n🌍 BY REGION")
        print("─" * 50)
        for r, cnt in sorted(regions.items(), key=lambda kv: -kv[1]):
            print(f"  {region_display(r):<40} {cnt}")

    if chips:
        print(f"\n💾 BY CHIP TYPE")
        print("─" * 50)
        for chip, cnt in sorted(chips.items()):
            print(f"  {chip:<15} {cnt} model(s)")

    if iots:
        print(f"\n🔌 BY IOT CODENAME")
        print("─" * 50)
        for iot, cnt in sorted(iots.items()):
            print(f"  {iot:<20} {cnt} model(s)")


# ---------------------------------------------------------------------------
# Interactive + CLI
# ---------------------------------------------------------------------------

def show_menu():
    print("\n" + "=" * 50)
    print("🖨️  XEROX CONSUMABLES LIBRARY")
    print("=" * 50)
    print("1. 🔍 Search by Printer Model")
    print("2. 🔢 Search by Part Number")
    print("3. 🎨 Search by Color (K/C/M/Y/GD/GND/...)")
    print("4. 🔌 Search by IOT Codename")
    print("5. 🌍 Search by Region/Zone")
    print("6. 📊 Search by Yield Range")
    print("7. 🔧 Search by Consumable Type (toner/drum)")
    print("8. 💾 Search by Chip Type")
    print("9. 📋 List All Models")
    print("10. ➕ Add New Item")
    print("11. 📥 Import from Text")
    print("12. 📤 Export to JSON")
    print("13. 📊 Show Statistics")
    print("0. 🚪 Exit")
    print("-" * 50)


def interactive_mode():
    while True:
        show_menu()
        try:
            choice = input("\nSelect option (0-13): ").strip()
            if choice == "0":
                print("\n👋 Goodbye!")
                break
            elif choice == "1":
                display_results_clustered(search_data("model",
                    input("Printer model: ").strip()))
            elif choice == "2":
                display_results_simple(search_data("part",
                    input("Part number: ").strip()))
            elif choice == "3":
                print("Codes: K C M Y GD SV GN BL R GY W T MONO COL FC-COL (or full names)")
                display_results_clustered(search_data("color",
                    input("Color: ").strip()))
            elif choice == "4":
                display_results_clustered(search_data("iot",
                    input("IOT codename: ").strip()))
            elif choice == "5":
                print("Codes: AP ANZ Brazil China EE EU JP Korea LA MEA NA SEA")
                display_results_clustered(search_data("region",
                    input("Region/Zone: ").strip()))
            elif choice == "6":
                print("\nYield examples:  5000-10000 | >5000 | <10000 | 5000")
                display_results_clustered(search_data("yield",
                    input("Yield range: ").strip()))
            elif choice == "7":
                display_results_clustered(search_data("consumable_type",
                    input("Consumable type (toner/drum): ").strip()))
            elif choice == "8":
                display_results_clustered(search_data("chip_type",
                    input("Chip type: ").strip()))
            elif choice == "9":
                list_all()
            elif choice == "10":
                add_item()
            elif choice == "11":
                import_from_text()
            elif choice == "12":
                export_to_json()
            elif choice == "13":
                show_statistics()
            else:
                print("❌ Invalid choice.")
            input("\nPress Enter to continue...")
        except KeyboardInterrupt:
            print("\n\n👋 Goodbye!")
            break
        except Exception as e:
            print(f"❌ Error: {e}")


def command_line_mode():
    parser = argparse.ArgumentParser(
        description="Xerox Consumables Library - search and manage printer consumables",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s --search-model "DC-5000"
  %(prog)s --search-part "CT350769"
  %(prog)s --search-color "C"
  %(prog)s --search-color "GND"
  %(prog)s --search-iot "Einst"
  %(prog)s --search-chip "HFD1"
  %(prog)s --search-region "North America"
  %(prog)s --search-yield ">50000"
  %(prog)s --list-all --stats
  %(prog)s --interactive

  Combine filters (AND):
  %(prog)s --search-model "C60/" --search-type drum
  %(prog)s --search-color C --search-region AP
        """,
    )
    parser.add_argument("--search-model")
    parser.add_argument("--search-part")
    parser.add_argument("--search-color")
    parser.add_argument("--search-iot")
    parser.add_argument("--search-region")
    parser.add_argument("--search-chip")
    parser.add_argument("--search-yield")
    parser.add_argument("--search-type")
    parser.add_argument("--list-all", action="store_true")
    parser.add_argument("--add-item", action="store_true")
    parser.add_argument("--import-text", action="store_true")
    parser.add_argument("--export-json", action="store_true")
    parser.add_argument("--stats", action="store_true")
    parser.add_argument("--interactive", "-i", action="store_true")

    args = parser.parse_args()
    if not any(vars(args).values()):
        parser.print_help()
        return
    if args.interactive:
        interactive_mode()
        return

    # Combined search: AND all active filters into one pass.
    flt = {}
    if args.search_model:  flt["model"] = args.search_model
    if args.search_part:   flt["part"] = args.search_part
    if args.search_color:  flt["color"] = args.search_color
    if args.search_iot:    flt["iot"] = args.search_iot
    if args.search_region: flt["region"] = args.search_region
    if args.search_chip:   flt["chip_type"] = args.search_chip
    if args.search_yield:  flt["yield"] = args.search_yield
    if args.search_type:   flt["consumable_type"] = args.search_type

    if flt:
        results = search_data_multi(flt)
        if "part" in flt:
            display_results_simple(results)
        else:
            display_results_clustered(results)

    if args.list_all:    list_all()
    if args.add_item:    add_item()
    if args.import_text: import_from_text()
    if args.export_json: export_to_json()
    if args.stats:       show_statistics()


def main():
    print("🖨️  Xerox Consumables Library")
    print("=" * 40)
    if not Path(DATA_FILE).exists():
        print(f"⚠️  Database file '{DATA_FILE}' not found.")
        print("   The application will work with an empty database.\n")
    if len(sys.argv) > 1:
        command_line_mode()
    else:
        interactive_mode()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n👋 Goodbye!")
    except Exception as e:
        print(f"❌ Unexpected error: {e}")