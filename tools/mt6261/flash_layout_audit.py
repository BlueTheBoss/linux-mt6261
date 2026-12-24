#!/usr/bin/env python3
"""Read-only validation of an explicitly evidenced NOR layout manifest.

This tool never accesses a flash device. A manifest is a set of claims supplied
by its author; validation checks arithmetic, containment and overlap only.
"""

import argparse
import hashlib
import json
from pathlib import Path
import sys

EVIDENCE_STATES = {"verified", "reported", "unknown"}


def _uint(value, label):
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{label} must be a nonnegative integer")
    return value


def _bounded_range(offset, length, limit, label):
    offset = _uint(offset, f"{label}.offset")
    length = _uint(length, f"{label}.length")
    if length == 0:
        raise ValueError(f"{label}.length must be nonzero")
    if offset > limit or length > limit - offset:
        raise ValueError(f"{label} range exceeds NOR capacity")
    return offset, offset + length


def audit_manifest(path: Path) -> dict:
    manifest = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(manifest, dict):
        raise ValueError("manifest root must be an object")
    if manifest.get("format") != "lavos-nor-layout-v1":
        raise ValueError("unsupported or missing manifest format")
    device = manifest.get("device")
    if not isinstance(device, dict):
        raise ValueError("device must be an object")
    capacity = _uint(device.get("capacity_bytes"), "device.capacity_bytes")
    if capacity == 0:
        raise ValueError("device.capacity_bytes must be nonzero")
    state = device.get("evidence_state")
    if state not in EVIDENCE_STATES:
        raise ValueError("device.evidence_state must be verified, reported, or unknown")
    if not isinstance(device.get("evidence"), str) or not device["evidence"].strip():
        raise ValueError("device.evidence must identify the source of the capacity claim")

    regions = manifest.get("regions")
    if not isinstance(regions, list) or not regions:
        raise ValueError("regions must be a nonempty array")
    ranges = []
    names = set()
    all_verified = state == "verified"
    for region in regions:
        if not isinstance(region, dict):
            raise ValueError("each region must be an object")
        name = region.get("name")
        if not isinstance(name, str) or not name or name in names:
            raise ValueError("region names must be nonempty and unique")
        names.add(name)
        rstate = region.get("evidence_state")
        if rstate not in EVIDENCE_STATES:
            raise ValueError(f"region {name}: invalid evidence_state")
        if not isinstance(region.get("evidence"), str) or not region["evidence"].strip():
            raise ValueError(f"region {name}: evidence source is required")
        start, end = _bounded_range(region.get("offset"), region.get("length"),
                                    capacity, f"region {name}")
        ranges.append((start, end, name))
        all_verified &= rstate == "verified"
    ranges.sort()
    for previous, current in zip(ranges, ranges[1:]):
        if current[0] < previous[1]:
            raise ValueError(f"regions {previous[2]} and {current[2]} overlap")

    placements = manifest.get("placements", [])
    if not isinstance(placements, list):
        raise ValueError("placements must be an array")
    placement_ranges = []
    base = path.parent
    results = []
    for placement in placements:
        if not isinstance(placement, dict):
            raise ValueError("each placement must be an object")
        name = placement.get("name")
        region_name = placement.get("region")
        if not isinstance(name, str) or not name:
            raise ValueError("placement name must be nonempty")
        region = next((r for r in regions if r["name"] == region_name), None)
        if region is None:
            raise ValueError(f"placement {name}: unknown region {region_name!r}")
        relative_path = placement.get("path")
        if not isinstance(relative_path, str) or not relative_path:
            raise ValueError(f"placement {name}: path must be a nonempty string")
        image_path = (base / relative_path).resolve()
        try:
            image_path.relative_to(base.resolve())
        except ValueError as exc:
            raise ValueError(f"placement {name}: image path escapes manifest directory") from exc
        blob = image_path.read_bytes()
        offset, end = _bounded_range(placement.get("offset"), len(blob), capacity,
                                     f"placement {name}")
        rstart, rend = region["offset"], region["offset"] + region["length"]
        if offset < rstart or end > rend:
            raise ValueError(f"placement {name} does not fit region {region_name}")
        placement_ranges.append((offset, end, name))
        results.append({"name": name, "region": region_name, "offset": offset,
                        "length": len(blob), "sha256": hashlib.sha256(blob).hexdigest()})
    placement_ranges.sort()
    for previous, current in zip(placement_ranges, placement_ranges[1:]):
        if current[0] < previous[1]:
            raise ValueError(f"placements {previous[2]} and {current[2]} overlap")

    covered = sum(end - start for start, end, _ in ranges)
    return {
        "structurally_valid": True,
        "capacity_bytes": capacity,
        "device_evidence_state": state,
        "regions": [{"name": name, "offset": start, "length": end - start}
                    for start, end, name in ranges],
        "unmapped_bytes": capacity - covered,
        "placements": results,
        "layout_evidence_complete": bool(all_verified),
        "installation_ready": False,
        "limitation": ("checks manifest arithmetic and file placement only; does not inspect NOR, "
                       "authenticate GFH signatures, prove bootloader acceptance, or authorize writes"),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--require-verified-evidence", action="store_true",
                        help="reject any device or region claim not marked verified")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        result = audit_manifest(args.manifest)
        if args.require_verified_evidence and not result["layout_evidence_complete"]:
            raise ValueError("manifest contains reported or unknown hardware evidence")
    except (OSError, ValueError, json.JSONDecodeError, TypeError) as exc:
        print(f"flash_layout_audit: {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        for key, value in result.items():
            print(f"{key}: {value}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
