#!/usr/bin/env python3
"""Validate metadata for stock MT6261 DSP loads; never emit payload bytes."""
from __future__ import annotations

import argparse
from itertools import islice
import json
from pathlib import Path
from typing import Iterable, Sequence

try:
    from .stock_audio import TABLES, selector_words, descriptor
except ImportError:  # same-directory script import in tools/audio
    from stock_audio import TABLES, selector_words, descriptor

XIP_BASE = 0x10000000
MAX_MANIFEST_LINES = 128
MAX_MANIFEST_LINE = 1024
MAX_IMAGE_BYTES = 4 * 1024 * 1024
SegmentKey = tuple[int, int, int]  # (table selector, bank, descriptor VA)


class LoadValidationError(ValueError):
    """A selector/load result cannot be accepted as complete."""


SEGMENT_NAMES = {
    (255, 4): "C03", (24, 4): "C02",
    (5, 4): "C01", (5, 6): "C09", (5, 3): "C10",
    (7, 4): "C05", (7, 3): "C11",
    (25, 4): "C04", (30, 3): "C15",
    (6001, 4): "C06", (6001, 3): "C12",
    (6002, 4): "C07", (6002, 3): "C13",
    (6003, 4): "C08", (6003, 3): "C14",
}


def _key(row: tuple[int, int, int, bool]) -> SegmentKey:
    selector, bank, table_va, _stored = row
    return selector, bank, table_va


_TABLE_KEYS = tuple(_key(row) for row in TABLES)
_COMMON = (_TABLE_KEYS[0], _TABLE_KEYS[1])  # stock C03 then C02
_BY_SELECTOR = {
    selector: tuple(_key(row) for row in TABLES if row[0] == selector)
    for selector in (5, 7, 25, 30, 6001, 6002, 6003)
}


def required_segments(selector: int) -> tuple[SegmentKey, ...]:
    """Return stock-ordered segment keys for one loader selector.

    Keys are `(table_selector, bank, descriptor_va)`, not a set of bank IDs.
    The key preserves separate C03/C02 and other segments that share a bank.
    Selector 30 is the stock special case that skips C03/C02 and loads C15.
    """
    if isinstance(selector, bool) or not isinstance(selector, int):
        raise LoadValidationError("selector must be an integer")
    if selector == 30:
        return _BY_SELECTOR[30]
    if selector in (0, 24):
        return _COMMON
    if selector in _BY_SELECTOR:
        return _COMMON + _BY_SELECTOR[selector]
    raise LoadValidationError(f"unsupported selector {selector}")


def _segment_label(key: SegmentKey) -> str:
    selector, bank, _table_va = key
    name = SEGMENT_NAMES.get((selector, bank), f"selector-{selector}")
    return f"{name}(bank{bank},table=0x{key[2]:08X})"


def validate_load(selector: int, banks: Iterable[SegmentKey], result: int) -> None:
    """Accept only a zero return and the complete, unique, ordered segment list.

    The entries must be exact
    SegmentKeys from `required_segments`; plain bank numbers are rejected.
    """
    expected = required_segments(selector)
    if isinstance(result, bool) or not isinstance(result, int) or result != 0:
        raise LoadValidationError(f"selector {selector}: load result must be integer zero (got {result!r})")
    try:
        actual = tuple(islice(banks, len(expected) + 1))
    except TypeError as exc:
        raise LoadValidationError("banks must be an ordered iterable of SegmentKeys") from exc
    for key in actual:
        if (not isinstance(key, tuple) or len(key) != 3
                or any(isinstance(value, bool) or not isinstance(value, int) for value in key)):
            raise LoadValidationError("banks entries must be (table_selector, bank, table_va) integer tuples")
    if len(set(actual)) != len(actual):
        raise LoadValidationError("duplicate segment key")
    if actual == expected:
        return None
    missing = [key for key in expected if key not in actual]
    extra = [key for key in actual if key not in expected]
    if missing:
        labels = ", ".join(_segment_label(key) for key in missing)
        raise LoadValidationError(f"selector {selector}: missing required segment(s): {labels}")
    if extra:
        labels = ", ".join(_segment_label(key) for key in extra)
        raise LoadValidationError(f"selector {selector}: unexpected segment(s): {labels}")
    raise LoadValidationError(f"selector {selector}: segment order does not match stock load order")


def _parse_fields(line: str, line_no: int) -> tuple[str, dict[str, str]]:
    parts = line.split()
    kind = parts[0]
    fields: dict[str, str] = {}
    for item in parts[1:]:
        if "=" not in item:
            raise ValueError(f"line {line_no}: malformed field")
        name, value = item.split("=", 1)
        if not name or not value or name in fields:
            raise ValueError(f"line {line_no}: malformed or duplicate field")
        fields[name] = value
    return kind, fields


def _read_manifest(path: Path) -> list[tuple[str, dict[str, str]]]:
    rows: list[tuple[str, dict[str, str]]] = []
    with path.open("r", encoding="ascii") as stream:
        line_no = 0
        while True:
            line = stream.readline(MAX_MANIFEST_LINE + 1)
            if line == "":
                break
            line_no += 1
            if line_no > MAX_MANIFEST_LINES:
                raise ValueError(f"manifest exceeds {MAX_MANIFEST_LINES} physical lines")
            if len(line) > MAX_MANIFEST_LINE:
                raise ValueError(f"line {line_no}: manifest line too long")
            if not line.strip():
                continue
            rows.append(_parse_fields(line, line_no))
    return rows


def _parse_int(value: str, label: str, line_no: int) -> int:
    try:
        return int(value, 0)
    except ValueError as exc:
        raise ValueError(f"line {line_no}: invalid {label}") from exc


def validate_stock_inputs(dump_path: str | Path, manifest_path: str | Path) -> dict[str, object]:
    """Recompute every manifest selector/table metadata row from pinned inputs."""
    image_path, input_path = Path(dump_path), Path(manifest_path)
    size = image_path.stat().st_size
    if size <= 0 or size > MAX_IMAGE_BYTES:
        raise ValueError(f"stock image size outside 1..{MAX_IMAGE_BYTES}")
    data = image_path.read_bytes()
    if len(data) != size:
        raise ValueError("stock image changed while being read")

    rows = _read_manifest(input_path)
    selectors = {s: (word, legacy) for s, word, legacy in selector_words(data)}
    selector_manifest: dict[int, tuple[int, int]] = {}
    table_manifest: list[dict[str, str]] = []
    for index, (kind, fields) in enumerate(rows, 1):
        if kind == "SELECTOR":
            if set(fields) != {"id", "stock", "legacy"}:
                raise ValueError(f"manifest row {index}: selector fields mismatch")
            ident = _parse_int(fields["id"], "selector id", index)
            values = (_parse_int(fields["stock"], "stock value", index),
                      _parse_int(fields["legacy"], "legacy value", index))
            if ident in selector_manifest:
                raise ValueError(f"manifest row {index}: duplicate selector {ident}")
            selector_manifest[ident] = values
        elif kind == "TABLE":
            required = {"selector", "bank", "table", "offset", "input", "declared", "dest_word", "input_sha256"}
            if set(fields) != required:
                raise ValueError(f"manifest row {index}: table fields mismatch")
            table_manifest.append(fields)
        else:
            raise ValueError(f"manifest row {index}: unknown row kind")

    if list(selector_manifest.items()) != list(selectors.items()):
        raise ValueError("selector rows/order do not match the pinned Thumb arithmetic check")
    if len(table_manifest) != len(TABLES):
        raise ValueError(f"expected {len(TABLES)} TABLE rows, found {len(table_manifest)}")

    for index, (fields, (selector, bank, table_va, stored)) in enumerate(zip(table_manifest, TABLES), 1):
        line_no = index
        try:
            actual_selector = _parse_int(fields["selector"], "selector", line_no)
            actual_bank = _parse_int(fields["bank"], "bank", line_no)
            actual_table = _parse_int(fields["table"], "table", line_no)
            expected_table = descriptor(data, XIP_BASE, table_va, stored)
        except (KeyError, ValueError) as exc:
            raise ValueError(f"TABLE row {index}: descriptor validation failed") from exc
        offset, packed_size, decoded_size, dest_word, input_hash = expected_table
        expected = (selector, bank, table_va, offset, packed_size, decoded_size, dest_word, input_hash)
        found = (actual_selector, actual_bank, actual_table,
                 _parse_int(fields["offset"], "offset", line_no),
                 _parse_int(fields["input"], "input", line_no),
                 _parse_int(fields["declared"], "declared", line_no),
                 _parse_int(fields["dest_word"], "dest_word", line_no),
                 fields["input_sha256"])
        if found != expected:
            raise ValueError(f"TABLE row {index}: metadata differs from descriptor")
    return {
        "selector_rows_validated": len(selector_manifest),
        "table_rows_validated": len(table_manifest),
        "image_bytes": len(data),
        "selector_ids": sorted(selector_manifest),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dump", type=Path)
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args(argv)
    try:
        result = validate_stock_inputs(args.dump, args.manifest)
    except (OSError, ValueError) as exc:
        print(json.dumps({"status": "INVALID", "error": str(exc)}, sort_keys=True))
        return 2
    print(json.dumps({"status": "VALID", **result}, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
