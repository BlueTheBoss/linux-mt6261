#!/usr/bin/env python3
"""Validate structure and source references in the MT6261 machine spec."""

import argparse
import json
from pathlib import Path
import sys


def _integer(value, label, errors):
    try:
        return int(value, 0) if isinstance(value, str) else int(value)
    except (TypeError, ValueError):
        errors.append("%s is not an integer or base-prefixed integer string" % label)
        return None


def validate(spec, root):
    errors = []
    if spec.get("schema_version") != 1:
        errors.append("schema_version must be 1")
    target = spec.get("target")
    if not isinstance(target, dict):
        errors.append("target must be an object")
        target = {}
    allowed = target.get("evidence_policy")
    if not isinstance(allowed, list) or not allowed:
        errors.append("target.evidence_policy must be a non-empty list")
        allowed = []

    regions = spec.get("memory_regions")
    if not isinstance(regions, list):
        errors.append("memory_regions must be an array")
        regions = []
    region_names = set()
    parsed_regions = []
    for index, region in enumerate(regions):
        label = "memory_regions[%d]" % index
        if not isinstance(region, dict):
            errors.append("%s must be an object" % label)
            continue
        name = region.get("name")
        if not isinstance(name, str) or not name:
            errors.append("%s.name must be a non-empty string" % label)
        elif name in region_names:
            errors.append("duplicate memory region name %s" % name)
        else:
            region_names.add(name)
        base = _integer(region.get("base"), label + ".base", errors)
        size = _integer(region.get("size"), label + ".size", errors)
        if base is None or size is None:
            continue
        if base < 0 or size <= 0 or base + size > 0x100000000:
            errors.append("%s has invalid 32-bit address bounds" % label)
        else:
            parsed_regions.append((base, base + size, region.get("kind"), name))
        if region.get("evidence") not in allowed:
            errors.append("%s.evidence is not in target.evidence_policy" % label)

    physical = sorted((a, b, kind, name) for a, b, kind, name in parsed_regions
                      if kind != "configured_ram_span")
    for left, right in zip(physical, physical[1:]):
        if left[1] > right[0]:
            errors.append("physical memory regions overlap: %s and %s" %
                          (left[3], right[3]))
    for start, end, kind, name in parsed_regions:
        if kind == "configured_ram_span" and not any(
                parent_kind == "ram" and parent_start <= start and end <= parent_end
                for parent_start, parent_end, parent_kind, _ in parsed_regions):
            errors.append("configured RAM span %s is not contained in a RAM region" % name)

    registers = spec.get("registers")
    if not isinstance(registers, list):
        errors.append("registers must be an array")
        registers = []
    register_names = set()
    for index, register in enumerate(registers):
        label = "registers[%d]" % index
        if not isinstance(register, dict):
            errors.append("%s must be an object" % label)
            continue
        name = register.get("name")
        if not isinstance(name, str) or not name:
            errors.append("%s.name must be a non-empty string" % label)
        elif name in register_names:
            errors.append("duplicate register name %s" % name)
        else:
            register_names.add(name)
        address = _integer(register.get("address"), label + ".address", errors)
        width = register.get("width_bits")
        if address is not None and not 0 <= address < 0x100000000:
            errors.append("%s.address is outside 32-bit address space" % label)
        if width not in (8, 16, 32, 64):
            errors.append("%s.width_bits must be one of 8, 16, 32, 64" % label)
        elif address is not None and address % (width // 8):
            errors.append("%s.address is not aligned to its declared width" % label)
        if register.get("evidence") not in allowed:
            errors.append("%s.evidence is not in target.evidence_policy" % label)
        if not isinstance(register.get("semantics"), str) or not register["semantics"].strip():
            errors.append("%s.semantics must be a non-empty string" % label)
        sources = register.get("sources", register.get("source"))
        if isinstance(sources, str):
            sources = [item.strip() for item in sources.split(";") if item.strip()]
        if not isinstance(sources, list) or not sources:
            errors.append("%s must cite source or sources" % label)
            continue
        for source in sources:
            if not isinstance(source, str) or not source:
                errors.append("%s has an invalid source reference" % label)
                continue
            # Source references may append :line or :symbol annotations.
            path = source.split(":", 1)[0]
            if not (root / path).exists():
                errors.append("%s source does not exist: %s" % (label, path))

        detail = register.get("register_detail")
        detail_label = label + ".register_detail"
        if not isinstance(detail, dict):
            errors.append("%s must be an object with explicit provenance fields" % detail_label)
            continue
        if detail.get("access_width_bits") != width:
            errors.append("%s.access_width_bits must match width_bits" % detail_label)
        expected_fields = {
            "reset_behavior": {"known", "unknown", "loader_seeded"},
            "bit_definitions": {"complete", "partial", "unknown"},
            "read_semantics": {"complete", "partial", "unknown"},
            "write_semantics": {"complete", "partial", "unknown"},
            "physical_evidence": {"observed", "not_observed"},
            "emulator_assumptions": {
                "partial_model", "host_fixture_only", "fail_closed", "not_mapped"
            },
        }
        for field, statuses in expected_fields.items():
            value = detail.get(field)
            if not isinstance(value, dict):
                errors.append("%s.%s must be an object" % (detail_label, field))
                continue
            if value.get("status") not in statuses:
                errors.append("%s.%s.status is invalid" % (detail_label, field))
            if not isinstance(value.get("detail"), str) or not value["detail"].strip():
                errors.append("%s.%s.detail must be non-empty" % (detail_label, field))
        provenance = detail.get("source_provenance")
        if not isinstance(provenance, list) or not provenance or not all(
                isinstance(item, str) and item for item in provenance):
            errors.append("%s.source_provenance must be a non-empty string array" % detail_label)
        unresolved = detail.get("unresolved_semantics")
        if not isinstance(unresolved, list) or not unresolved or not all(
                isinstance(item, str) and item.strip() for item in unresolved):
            errors.append("%s.unresolved_semantics must be a non-empty string array" % detail_label)
    return errors


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", nargs="?", type=Path,
                        default=Path("docs/hardware/mt6261-spec.json"))
    args = parser.parse_args(argv)
    root = Path(__file__).resolve().parents[1]
    try:
        spec = json.loads(args.spec.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    errors = validate(spec, root)
    if errors:
        for error in errors:
            print("ERROR: " + error, file=sys.stderr)
        return 1
    print("hardware spec valid: %d memory regions, %d registers" %
          (len(spec["memory_regions"]), len(spec["registers"])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
