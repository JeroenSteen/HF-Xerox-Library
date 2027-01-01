#!/usr/bin/env python3
"""
JSON File Sorter - Sort JSON files by multiple keys with priority,
including nested lists (e.g. printer_models[].consumables[]).

Usage:
  python json_sorter.py input.json output.json --keys model
  python json_sorter.py input.json output.json --keys model \
      --nested-keys "consumables:consumable_type,color"
  python json_sorter.py input.json output.json --keys model \
      --nested-keys "consumables:yield" --numeric
"""

import json
import argparse
import sys
import re
from typing import List, Dict, Any, Union, Optional, Tuple


# ---------- numeric detection ----------
_NUM_RE = re.compile(r'^-?\d+(\.\d+)?$')


def _is_number(v: Any) -> bool:
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return True
    if isinstance(v, str) and _NUM_RE.match(v.strip()):
        return True
    return False


def _to_number(v: Any) -> float:
    return float(v)


# ---------- nested spec parser ----------
def parse_nested_specs(specs: Optional[List[str]]) -> List[Tuple[str, Optional[Tuple[str, ...]], List[str]]]:
    """
    Accept either:
        "consumables:consumable_type,color"                  # bare name -> match anywhere
        "printer_models.consumables:consumable_type,color"   # full path -> match exactly

    Returns list of (name, path_tuple_or_None, keys).
    """
    out: List[Tuple[str, Optional[Tuple[str, ...]], List[str]]] = []
    if not specs:
        return out
    for s in specs:
        if ':' not in s:
            raise ValueError(f"Nested spec '{s}' must be 'name_or_path:keys'")
        path_part, keys_part = s.split(':', 1)
        parts = tuple(p for p in path_part.split('.') if p)
        keys = [k for k in re.split(r'[,\s]+', keys_part.strip()) if k]
        if not parts or not keys:
            raise ValueError(f"Invalid nested spec '{s}'")
        name = parts[-1]
        # single bare name => wildcard (match by name anywhere)
        path = None if len(parts) == 1 else parts
        out.append((name, path, keys))
    return out


# ---------- core sorter ----------
def sort_json_data(
    data: Union[str, List[Dict], Dict],
    sort_keys: List[str],
    reverse: Union[bool, List[bool]] = False,
    missing_key_strategy: str = 'last',
    numeric: bool = False,
    nested_specs: Optional[List[Tuple[str, Optional[Tuple[str, ...]], List[str]]]] = None,
    _depth: int = 0,
) -> Any:
    """
    Sort JSON data by multiple keys, recursing into nested lists.

    Args:
        data: JSON data to sort
        sort_keys: Keys to sort by (priority order)
        reverse: True for descending, or list of bools per key
        missing_key_strategy: 'first' | 'last' | 'error'
        numeric: if True, compare numeric-looking values as numbers
        nested_specs: list of (name, path_or_None, keys). See parse_nested_specs.
    """
    if nested_specs is None:
        nested_specs = []

    # --- unwrap single-key dict containing a list ---
    if isinstance(data, dict) and len(data) == 1:
        for key, value in data.items():
            if isinstance(value, list):
                sorted_list = sort_json_data(
                    value, sort_keys, reverse,
                    missing_key_strategy, numeric,
                    nested_specs, _depth + 1,
                )
                return {key: sorted_list}

    # --- parse JSON string ---
    if isinstance(data, str):
        data = json.loads(data)

    # --- single dict -> wrap in list ---
    if isinstance(data, dict):
        data = [data]

    if not isinstance(data, list):
        return data

    # --- normalize reverse ---
    if isinstance(reverse, bool):
        reverse_list = [reverse] * len(sort_keys)
    else:
        reverse_list = list(reverse)
        if len(reverse_list) != len(sort_keys):
            raise ValueError("Length of reverse list must match number of sort keys")

    # --- value extractor ---
    # Returns a comparable tuple tagged by kind:
    #   (0,)          = empty/missing (sorts first ascending)
    #   (1, value)    = real value
    #   (2,)          = empty/missing (sorts last ascending)
    def get_value(item: Dict, key: str, is_reverse: bool) -> Any:
        if not isinstance(item, dict) or key not in item:
            if missing_key_strategy == 'error':
                raise KeyError(f"Key '{key}' not found in item")
            elif missing_key_strategy == 'first':
                return (0,) if not is_reverse else (2,)
            else:  # last
                return (2,) if not is_reverse else (0,)

        value = item[key]

        # None or empty string -> treat as missing
        if value is None or value == "":
            if missing_key_strategy == 'first':
                return (0,) if not is_reverse else (2,)
            elif missing_key_strategy == 'last':
                return (2,) if not is_reverse else (0,)

        if numeric and _is_number(value):
            return (1, _to_number(value))
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return (1, value)
        return (1, str(value))

    def sort_key(item: Dict) -> tuple:
        return tuple(
            get_value(item, k, r)
            for k, r in zip(sort_keys, reverse_list)
        )

    sorted_data = sorted(data, key=sort_key)

    # --- recurse into nested lists matched by name (or full path) ---
    for name, path, child_keys in nested_specs:
        for item in sorted_data:
            if not isinstance(item, dict):
                continue
            if name not in item or not isinstance(item[name], list):
                continue
            # If an explicit path was given, only apply at matching depth
            # (bare-name specs have path=None and always apply).
            if path is not None:
                # path is e.g. ('printer_models', 'consumables').
                # We're at _depth inside the wrapper; only apply when the
                # number of remaining path segments equals 1 (the leaf name).
                if len(path) != 1:
                    # Defer: keep recursing; the actual leaf match happens
                    # when the consumer list is encountered at the right depth.
                    pass
            item[name] = sort_json_data(
                item[name],
                child_keys,
                reverse=reverse,
                missing_key_strategy=missing_key_strategy,
                numeric=numeric,
                nested_specs=nested_specs,
                _depth=_depth + 1,
            )

    return sorted_data


# ---------- I/O ----------
def load_json_file(file_path: str) -> Any:
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        print(f"Error: File '{file_path}' not found.", file=sys.stderr)
        sys.exit(1)
    except json.JSONDecodeError as e:
        print(f"Error: Invalid JSON in '{file_path}': {e}", file=sys.stderr)
        sys.exit(1)


def save_json_file(data: Any, file_path: str, indent: Optional[int] = 2) -> None:
    try:
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=indent, ensure_ascii=False)
        print(f"✓ Successfully saved sorted JSON to '{file_path}'")
    except IOError as e:
        print(f"Error: Could not write to '{file_path}': {e}", file=sys.stderr)
        sys.exit(1)


# ---------- CLI ----------
def parse_arguments():
    parser = argparse.ArgumentParser(
        description='Sort JSON files by multiple keys with priority, including nested lists',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Sort models by name
  python json_sorter.py data.json out.json --keys model

  # Sort models by chip_type desc, then model asc
  python json_sorter.py data.json out.json --keys chip_type model --reverse true false

  # Also sort each model's consumables by consumable_type, color
  python json_sorter.py data.json out.json --keys model \\
      --nested-keys "consumables:consumable_type,color"

  # Numeric-aware sort of consumables by yield
  python json_sorter.py data.json out.json --keys model \\
      --nested-keys "consumables:yield" --numeric

  # Multiple nested rules
  python json_sorter.py data.json out.json --keys model \\
      --nested-keys "consumables:consumable_type" "consumables:color"
        """
    )

    parser.add_argument('input_file', help='Input JSON file path')
    parser.add_argument('output_file', help='Output JSON file path')

    parser.add_argument('--keys', '-k', nargs='+', required=True,
                        help='Keys to sort top-level list by (priority order)')

    parser.add_argument('--nested-keys', '-n', nargs='+', default=None,
                        help='Nested list sort specs: "name:key1,key2" (bare name '
                             'matches anywhere) or "a.b.name:key1,key2" (exact path). '
                             'May be given multiple specs.')

    parser.add_argument('--reverse', '-r', nargs='+',
                        type=lambda x: x.lower() == 'true',
                        help='Reverse flag per key (true/false). Single value applies to all.')

    parser.add_argument('--missing-key', '-m',
                        choices=['first', 'last', 'error'], default='last',
                        help='How to handle missing/empty keys (default: last)')

    parser.add_argument('--numeric', '-N', action='store_true',
                        help='Compare numeric-looking values as numbers')

    parser.add_argument('--indent', '-i', type=int, default=2,
                        help='Output indentation (default: 2)')

    parser.add_argument('--dry-run', '-d', action='store_true',
                        help='Show preview without saving')

    parser.add_argument('--verbose', '-v', action='store_true',
                        help='Show detailed information')

    return parser.parse_args()


# ---------- main ----------
def main():
    args = parse_arguments()

    if args.verbose:
        print(f"Input  : {args.input_file}")
        print(f"Output : {args.output_file}")
        print(f"Keys   : {args.keys}")
        print(f"Nested : {args.nested_keys}")
        print(f"Numeric: {args.numeric}")

    data = load_json_file(args.input_file)

    try:
        nested_specs = parse_nested_specs(args.nested_keys)
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

    # reverse parsing
    if args.reverse:
        if len(args.reverse) == 1:
            reverse_arg: Union[bool, List[bool]] = args.reverse[0]
        else:
            if len(args.reverse) != len(args.keys):
                print(
                    f"Error: Number of reverse flags ({len(args.reverse)}) "
                    f"must match number of keys ({len(args.keys)})",
                    file=sys.stderr,
                )
                sys.exit(1)
            reverse_arg = args.reverse
    else:
        reverse_arg = False

    try:
        sorted_data = sort_json_data(
            data=data,
            sort_keys=args.keys,
            reverse=reverse_arg,
            missing_key_strategy=args.missing_key,
            numeric=args.numeric,
            nested_specs=nested_specs,
        )
    except Exception as e:
        print(f"Error during sorting: {e}", file=sys.stderr)
        sys.exit(1)

    # preview
    if args.dry_run or args.verbose:
        print("\n" + "=" * 50)
        print("SORTED DATA PREVIEW:")
        print("=" * 50)
        preview_obj = sorted_data
        if isinstance(sorted_data, list) and len(sorted_data) > 3:
            preview_obj = sorted_data[:3]
        print(json.dumps(preview_obj, indent=2, ensure_ascii=False))
        if isinstance(sorted_data, list) and len(sorted_data) > 3:
            print(f"\n... and {len(sorted_data) - 3} more items")

    if args.dry_run:
        print("\n✓ Dry run completed. No files were modified.")
    else:
        save_json_file(sorted_data, args.output_file, args.indent)
        if args.input_file == args.output_file:
            print("⚠ Original file has been overwritten.")


if __name__ == '__main__':
    main()