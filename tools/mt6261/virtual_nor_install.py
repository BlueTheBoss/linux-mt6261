#!/usr/bin/env python3
"""Plan or apply a manifest placement to disposable virtual NOR files only.

The tool accepts regular host files, uses the host-only copy-on-write NOR
helper, and has no USB or device interface. Apply mode requires an empty
overlay and erased destination bytes; it does not erase or overwrite data.
"""

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import stat
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "emulator"))
from lavemu.nor import NorError, VirtualNorImage  # noqa: E402

_LAYOUT_PATH = Path(__file__).with_name("flash_layout_audit.py")
_SPEC = importlib.util.spec_from_file_location("flash_layout_audit", _LAYOUT_PATH)
_LAYOUT = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_LAYOUT)


def _sha256(path):
    import hashlib
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while True:
            chunk = stream.read(65536)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def _read_placement(manifest, name):
    data = json.loads(manifest.read_text(encoding="utf-8"))
    matches = [item for item in data.get("placements", []) if item.get("name") == name]
    if len(matches) != 1:
        raise ValueError("placement name must identify exactly one manifest entry")
    path = (manifest.parent / matches[0]["path"]).resolve()
    path.relative_to(manifest.parent.resolve())
    return matches[0], path.read_bytes()


def run(manifest, base, overlay, erase_size, page_size, apply_virtual, placement_name):
    audit = _LAYOUT.audit_manifest(manifest)
    _placement, payload = _read_placement(manifest, placement_name)
    if len(payload) == 0:
        raise ValueError("empty placement is not installable")
    if erase_size <= 0 or page_size <= 0 or erase_size % page_size:
        raise ValueError("erase size must be positive and divisible by page size")
    record = next(item for item in audit["placements"] if item["name"] == placement_name)
    if record["length"] != len(payload) or record["sha256"] != hashlib.sha256(
            payload).hexdigest():
        raise ValueError("placement changed between audit and virtual install")
    base_info = base.lstat()
    if not stat.S_ISREG(base_info.st_mode):
        raise ValueError("base NOR fixture must be a regular file, not a symlink or device")
    if base_info.st_size != audit["capacity_bytes"]:
        raise ValueError("base NOR fixture size does not match manifest capacity")
    if not apply_virtual:
        return {"mode": "plan-only", "virtual_install_applied": False,
                "installation_ready": False, "device_access": False,
                "base_sha256": _sha256(base), "placement": record}

    with VirtualNorImage(base, audit["capacity_bytes"], erase_size, page_size,
                         overlay_path=overlay) as nor:
        if nor.overlay_blocks:
            raise ValueError("virtual installation requires an empty overlay")
        offset = record["offset"]
        end = offset + len(payload)
        if nor.read(offset, len(payload)) != b"\xff" * len(payload):
            raise ValueError("virtual installation destination is not erased")
        try:
            position = 0
            while position < len(payload):
                address = offset + position
                amount = min(page_size - address % page_size,
                             len(payload) - position)
                nor.program(address, payload[position:position + amount])
                position += amount
            if nor.read(offset, len(payload)) != payload:
                raise ValueError("virtual NOR readback mismatch")
        except Exception:
            nor.discard()
            raise
        return {"mode": "virtual-cow-apply", "virtual_install_applied": True,
                "installation_ready": False, "device_access": False,
                "base_sha256": _sha256(base), "overlay": str(overlay),
                "overlay_blocks": nor.overlay_blocks, "range": [offset, end],
                "placement": record}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("base_image", type=Path)
    parser.add_argument("overlay", type=Path)
    parser.add_argument("--placement", required=True)
    parser.add_argument("--erase-size", type=lambda value: int(value, 0), required=True)
    parser.add_argument("--page-size", type=lambda value: int(value, 0), required=True)
    parser.add_argument("--apply-virtual", action="store_true",
                        help="write only the disposable host overlay (default is plan-only)")
    args = parser.parse_args()
    try:
        result = run(args.manifest, args.base_image, args.overlay,
                     args.erase_size, args.page_size, args.apply_virtual,
                     args.placement)
    except (OSError, ValueError, NorError, json.JSONDecodeError) as exc:
        print(f"virtual_nor_install: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
