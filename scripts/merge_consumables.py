
import csv
import json
import sys
from pathlib import Path
from collections import defaultdict, Counter


# ------------------------------------------------------------
# CONFIGURATION
# ------------------------------------------------------------

SOURCE_JSON = Path("xerox_data.json")
SHOP_CSV = Path("xerox_toner_partnumbers_fixed_v2.csv")

OUTPUT_JSON = Path("printers.json")
REPORT_FILE = Path("merge_report.txt")

COLOR_COLUMNS = {
    "cyan": "C",
    "magenta": "M",
    "yellow": "Y",
    "black": "K",
    "white": "W",
    "gold": "GD",
    "silver": "SV",
    "clear": "T",
}

PRINTER_FIELDS = [
    "model",
    "iot_codename",
    "chip_type",
    "consumables",
]

CONSUMABLE_FIELDS = [
    "part_number",
    "color",
    "consumable_type",
    "yield",
    "region_zone",
    "metered_sold",
]


# ------------------------------------------------------------
# HELPERS
# ------------------------------------------------------------

def clean(value):
    if value is None:
        return ""
    return str(value).strip()


def consumable_type_from_name(name):
    name = clean(name).lower()

    if "bundle" in name:
        return "bundle"

    return "toner"


def metadata_value(values):
    values = sorted(set(
        clean(value)
        for value in values
        if clean(value)
    ))

    if not values:
        return ""

    if len(values) == 1:
        return values[0]

    return values


def empty_consumable(part_number, color, consumable_type):
    return {
        "part_number": part_number,
        "color": color,
        "consumable_type": consumable_type,
        "yield": "",
        "region_zone": "",
        "metered_sold": "",
    }


# ------------------------------------------------------------
# READ SOURCE JSON
# ------------------------------------------------------------

def read_source_json(path):
    print("Loading source JSON...")

    with path.open("r", encoding="utf-8-sig") as file:
        data = json.load(file)

    if isinstance(data, dict):
        if "consumables" in data:
            data = data["consumables"]
        elif "data" in data:
            data = data["data"]
        else:
            raise ValueError(
                "Source JSON must be a list or contain "
                "'consumables' or 'data'."
            )

    if not isinstance(data, list):
        raise ValueError("Source JSON does not contain a list.")

    return data


# ------------------------------------------------------------
# READ SHOP CSV
# ------------------------------------------------------------

def read_shop_csv(path):
    print("Loading shop export...")

    rows = []

    with path.open(
        "r",
        encoding="utf-8-sig",
        newline=""
    ) as file:

        reader = csv.DictReader(file)

        required = [
            "name",
            "models",
            "sku",
            *COLOR_COLUMNS.keys(),
        ]

        missing = [
            column
            for column in required
            if column not in (reader.fieldnames or [])
        ]

        if missing:
            raise ValueError(
                "Missing CSV columns: " + ", ".join(missing)
            )

        for row in reader:
            rows.append(row)

    return rows


# ------------------------------------------------------------
# BUILD PRINTERS FROM SOURCE JSON
# ------------------------------------------------------------

def build_printers(source_rows):
    printers = {}

    metadata = defaultdict(lambda: {
        "iot_codename": [],
        "chip_type": [],
    })

    for row in source_rows:
        model = clean(row.get("printer_model"))

        if not model:
            continue

        if model not in printers:
            printers[model] = {
                "model": model,
                "iot_codename": "",
                "chip_type": "",
                "consumables": [],
            }

        metadata[model]["iot_codename"].append(
            row.get("iot_codename", "")
        )

        metadata[model]["chip_type"].append(
            row.get("chip_type", "")
        )

        consumable = {
            "part_number": clean(row.get("part_number")),
            "color": clean(row.get("color")),
            "consumable_type": clean(
                row.get("consumable_type")
            ),
            "yield": clean(row.get("yield")),
            "region_zone": clean(row.get("region_zone")),
            "metered_sold": clean(row.get("metered_sold")),
        }

        printers[model]["consumables"].append(consumable)

    conflicts = []

    for model, values in metadata.items():
        iot_values = metadata_value(values["iot_codename"])
        chip_values = metadata_value(values["chip_type"])

        printers[model]["iot_codename"] = iot_values
        printers[model]["chip_type"] = chip_values

        if isinstance(iot_values, list):
            conflicts.append(
                f"{model}: conflicting iot_codename values: {iot_values}"
            )

        if isinstance(chip_values, list):
            conflicts.append(
                f"{model}: conflicting chip_type values: {chip_values}"
            )

    return printers, conflicts


# ------------------------------------------------------------
# ADD SHOP CONSUMABLES
# ------------------------------------------------------------

def add_shop_consumables(printers, shop_rows):
    print("Merging shop consumables...")

    stats = Counter()
    created_models = []
    matched_models = set()
    rows_without_model = []

    for row_number, row in enumerate(shop_rows, start=2):

        model = clean(row.get("models"))
        product_name = clean(row.get("name"))

        if not model:
            stats["rows_without_model"] += 1
            rows_without_model.append(
                f"CSV row {row_number}: Missing model name"
            )
            continue

        # Create printer if it does not exist.

        if model not in printers:
            printers[model] = {
                "model": model,
                "iot_codename": "",
                "chip_type": "",
                "consumables": [],
            }

            created_models.append(model)
            stats["models_created"] += 1

            print(f"  NEW MODEL: {model}")

        else:
            matched_models.add(model)

        consumable_type = consumable_type_from_name(product_name)

        # Track part numbers already imported from color columns
        # in this CSV row only. Do not globally deduplicate.

        color_part_numbers = set()

        # ----------------------------------------------------
        # IMPORT COLOR COLUMNS
        # ----------------------------------------------------

        for column, color_code in COLOR_COLUMNS.items():

            part_number = clean(row.get(column))

            if not part_number:
                continue

            color_part_numbers.add(part_number)

            consumable = empty_consumable(
                part_number=part_number,
                color=color_code,
                consumable_type=consumable_type,
            )

            printers[model]["consumables"].append(consumable)

            stats["shop_consumables_added"] += 1
            stats[f"color_{color_code}"] += 1

        # ----------------------------------------------------
        # IMPORT SKU
        # ----------------------------------------------------

        sku = clean(row.get("sku"))

        if sku:

            # Skip SKU values containing BUNDLE.

            if "BUNDLE" in sku.upper():
                stats["sku_bundle_skipped"] += 1

            # Avoid duplicate if already imported from a color column.

            elif sku in color_part_numbers:
                stats["sku_already_in_color_column"] += 1

            # Import SKU as an additional part number.

            else:
                consumable = empty_consumable(
                    part_number=sku,
                    color="",
                    consumable_type=consumable_type,
                )

                printers[model]["consumables"].append(consumable)

                stats["shop_consumables_added"] += 1
                stats["sku_consumables_added"] += 1

        # ----------------------------------------------------
        # ROW STATISTICS
        # ----------------------------------------------------

        if color_part_numbers or (
            sku and "BUNDLE" not in sku.upper()
        ):
            stats["shop_rows_with_part_numbers"] += 1
        else:
            stats["shop_rows_without_part_numbers"] += 1

    return {
        "stats": stats,
        "created_models": created_models,
        "matched_models": matched_models,
        "rows_without_model": rows_without_model,
    }


# ------------------------------------------------------------
# VALIDATE OUTPUT
# ------------------------------------------------------------

def validate_printers(printers):
    for model, printer in printers.items():

        if set(printer.keys()) != set(PRINTER_FIELDS):
            raise ValueError(
                f"Invalid printer fields: {model}"
            )

        for consumable in printer["consumables"]:

            if set(consumable.keys()) != set(CONSUMABLE_FIELDS):
                raise ValueError(
                    f"Invalid consumable fields: {model}"
                )


# ------------------------------------------------------------
# WRITE JSON
# ------------------------------------------------------------

def write_output(printers, path):
    output = {
        "printer_models": list(printers.values())
    }

    with path.open("w", encoding="utf-8") as file:
        json.dump(
            output,
            file,
            indent=4,
            ensure_ascii=False
        )

        file.write("\n")

    print(f"Created: {path}")


# ------------------------------------------------------------
# WRITE REPORT
# ------------------------------------------------------------

def write_report(
    printers,
    source_rows,
    shop_rows,
    merge_result,
    conflicts,
    path
):
    stats = merge_result["stats"]

    lines = []

    lines.append("=" * 65)
    lines.append("XEROX CONSUMABLE MERGE REPORT")
    lines.append("=" * 65)
    lines.append("")

    lines.append(f"Source JSON records: {len(source_rows)}")
    lines.append(f"Shop CSV rows:       {len(shop_rows)}")
    lines.append(f"Final printer models: {len(printers)}")
    lines.append("")

    lines.append("-" * 65)
    lines.append("MERGE STATISTICS")
    lines.append("-" * 65)

    lines.append(
        f"Shop consumables added: "
        f"{stats['shop_consumables_added']}"
    )

    lines.append(
        f"Shop rows with part numbers: "
        f"{stats['shop_rows_with_part_numbers']}"
    )

    lines.append(
        f"Shop rows without part numbers: "
        f"{stats['shop_rows_without_part_numbers']}"
    )

    lines.append(
        f"New printer models created: "
        f"{stats['models_created']}"
    )

    lines.append(
        f"SKU consumables added: "
        f"{stats['sku_consumables_added']}"
    )

    lines.append(
        f"SKU bundles skipped: "
        f"{stats['sku_bundle_skipped']}"
    )

    lines.append(
        f"SKU already present in color column: "
        f"{stats['sku_already_in_color_column']}"
    )

    lines.append(
        f"Rows without model names: "
        f"{stats['rows_without_model']}"
    )

    lines.append("")
    lines.append("PART NUMBERS BY COLOR")
    lines.append("-" * 65)

    for color, code in COLOR_COLUMNS.items():
        lines.append(
            f"{color.capitalize():10} ({code:2}): "
            f"{stats[f'color_{code}']}"
        )

    lines.append(
        f"{'SKU only':10} ({'':2}): "
        f"{stats['sku_consumables_added']}"
    )

    lines.append("")
    lines.append("-" * 65)
    lines.append("NEWLY CREATED PRINTER MODELS")
    lines.append("-" * 65)

    if merge_result["created_models"]:
        for model in merge_result["created_models"]:
            count = len(printers[model]["consumables"])
            lines.append(
                f"{model} ({count} consumables)"
            )
    else:
        lines.append("None")

    lines.append("")
    lines.append("-" * 65)
    lines.append("METADATA CONFLICTS")
    lines.append("-" * 65)

    if conflicts:
        lines.extend(conflicts)
    else:
        lines.append("None")

    lines.append("")
    lines.append("-" * 65)
    lines.append("ROWS WITHOUT MODEL NAMES")
    lines.append("-" * 65)

    if merge_result["rows_without_model"]:
        lines.extend(merge_result["rows_without_model"])
    else:
        lines.append("None")

    lines.append("")
    lines.append("-" * 65)
    lines.append("PRINTER MODEL SUMMARY")
    lines.append("-" * 65)

    for model in sorted(printers):
        printer = printers[model]

        lines.append(
            f"{model}: {len(printer['consumables'])} consumables"
        )

    lines.append("")

    path.write_text(
        "\n".join(lines),
        encoding="utf-8"
    )

    print(f"Created: {path}")


# ------------------------------------------------------------
# MAIN
# ------------------------------------------------------------

def main():

    source_path = Path(
        sys.argv[1] if len(sys.argv) > 1 else SOURCE_JSON
    )

    shop_path = Path(
        sys.argv[2] if len(sys.argv) > 2 else SHOP_CSV
    )

    if not source_path.exists():
        raise FileNotFoundError(
            f"Source JSON not found: {source_path}"
        )

    if not shop_path.exists():
        raise FileNotFoundError(
            f"Shop CSV not found: {shop_path}"
        )

    source_rows = read_source_json(source_path)
    shop_rows = read_shop_csv(shop_path)

    printers, conflicts = build_printers(source_rows)

    merge_result = add_shop_consumables(
        printers,
        shop_rows
    )

    validate_printers(printers)

    write_output(printers, OUTPUT_JSON)

    write_report(
        printers,
        source_rows,
        shop_rows,
        merge_result,
        conflicts,
        REPORT_FILE
    )

    print("")
    print("=" * 65)
    print("MERGE COMPLETE")
    print("=" * 65)

    print(f"Printer models: {len(printers)}")

    print(
        f"New models: "
        f"{merge_result['stats']['models_created']}"
    )

    print(
        f"Shop consumables added: "
        f"{merge_result['stats']['shop_consumables_added']}"
    )

    print(
        f"SKU-only consumables: "
        f"{merge_result['stats']['sku_consumables_added']}"
    )

    print(
        f"SKU bundles skipped: "
        f"{merge_result['stats']['sku_bundle_skipped']}"
    )


if __name__ == "__main__":
    main()
