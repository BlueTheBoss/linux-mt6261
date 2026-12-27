#!/usr/bin/env python3
"""Build a deterministic ROMFS image in the reviewed virtual NOR app window."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/mt6261"))
import audit_bflt  # noqa: E402
import mkromfs  # noqa: E402

NOR_BASE = 0x10000000
NOR_SIZE = 0x00400000
APP_WINDOW_START = 0x00191000
APP_WINDOW_END = 0x001FC000
APP_PATH = "bin/xip_tiny_pic_xip.bflt"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def locate_file_data(image: bytes, wanted_path: str) -> tuple[int, int]:
    """Return payload offset and byte size after checking ROMFS directory links."""
    if image[:8] != mkromfs.ROMFS_MAGIC or len(image) < 32:
        raise ValueError("invalid ROMFS header")
    vol_end = image.find(b"\0", 16)
    if vol_end < 0:
        raise ValueError("unterminated ROMFS volume name")
    root = mkromfs._align16(vol_end + 1)

    def record(pos: int) -> tuple[int, int, int, str, int]:
        if pos < 0 or pos + 16 > len(image):
            raise ValueError("ROMFS record is outside image")
        nextfh, spec, size, _checksum = __import__("struct").unpack_from(">IIII", image, pos)
        name_end = image.find(b"\0", pos + 16)
        if name_end < 0:
            raise ValueError("unterminated ROMFS filename")
        name = image[pos + 16:name_end].decode("utf-8")
        data_offset = mkromfs._align16(name_end + 1)
        if data_offset > len(image) or size > len(image) - data_offset:
            raise ValueError("ROMFS record payload is outside image")
        return nextfh, spec, size, name, data_offset

    # The root inode's linked entries begin with dot and dot-dot.
    _next, _spec, _size, root_name, _data = record(root)
    if root_name != ".":
        raise ValueError("ROMFS root entry is not dot")
    child = _next & ~0xF
    target_parent = wanted_path.split("/")[:-1]
    target_name = wanted_path.split("/")[-1]
    directory_start = root
    for component in target_parent:
        pos = directory_start
        found = None
        visited = set()
        while pos:
            if pos in visited:
                raise ValueError("ROMFS directory link loop")
            visited.add(pos)
            nextfh, spec, _size, name, _data = record(pos)
            if name == component and (nextfh & 7) == mkromfs.ROMFH_DIR:
                found = spec
                break
            pos = nextfh & ~0xF
        if found is None:
            raise ValueError("ROMFS directory not found: " + component)
        directory_start = found

    pos = directory_start
    visited = set()
    while pos:
        if pos in visited:
            raise ValueError("ROMFS directory link loop")
        visited.add(pos)
        nextfh, _spec, size, name, data_offset = record(pos)
        if name == target_name:
            if (nextfh & 7) != mkromfs.ROMFH_REG or not (nextfh & mkromfs.ROMFH_EXEC):
                raise ValueError("target is not an executable ROMFS regular file")
            return data_offset, size
        pos = nextfh & ~0xF
    raise ValueError("ROMFS file not found: " + wanted_path)


def build(binary_path: Path, nor_path: Path, romfs_path: Path,
          manifest_path: Path) -> dict:
    binary_path = binary_path.resolve()
    binary = binary_path.read_bytes()
    audit = audit_bflt.parse_bflt_header(binary)
    if audit["stack_size"] < 1024:
        raise ValueError("bFLT stack is below the prototype minimum")
    if audit["flags"] & (audit_bflt.BFLT_FLAG_RAM | audit_bflt.BFLT_FLAG_GZIP |
                          audit_bflt.BFLT_FLAG_GZDATA):
        raise ValueError("application is not an uncompressed XIP bFLT")
    gotpic = bool(audit["flags"] & audit_bflt.BFLT_FLAG_GOTPIC)
    if audit["reloc_count"] and not gotpic:
        raise ValueError("runtime relocations require the audited GOTPIC contract")

    import tempfile
    with tempfile.TemporaryDirectory(prefix="lavos-app-xip-") as temporary:
        tree = Path(temporary) / "tree"
        target = tree / APP_PATH
        target.parent.mkdir(parents=True)
        target.write_bytes(binary)
        target.chmod(0o755)
        romfs = mkromfs.build_romfs_from_tree(
            mkromfs.load_directory_tree(tree), volume_name="lavos-app-xip-v1")

    file_offset, file_size = locate_file_data(romfs, APP_PATH)
    if file_size != len(binary) or romfs[file_offset:file_offset + file_size] != binary:
        raise ValueError("ROMFS executable bytes do not match the audited bFLT")
    if romfs.count(binary) != 1:
        raise ValueError("bFLT payload is not unique in the generated ROMFS")
    if len(romfs) > APP_WINDOW_END - APP_WINDOW_START:
        raise ValueError("ROMFS exceeds the reviewed application NOR window")

    nor = bytearray(b"\xff" * NOR_SIZE)
    nor[APP_WINDOW_START:APP_WINDOW_START + len(romfs)] = romfs
    file_nor_offset = APP_WINDOW_START + file_offset
    file_end = file_nor_offset + file_size
    romfs_end = APP_WINDOW_START + len(romfs)
    if file_nor_offset < APP_WINDOW_START or file_end > APP_WINDOW_END:
        raise ValueError("executable placement crosses protected NOR boundary")
    if gotpic and NOR_BASE + file_nor_offset + 64 != 0x10191140:
        raise ValueError("GOTPIC text was linked for a different NOR address")
    if gotpic and audit["entry"] != 64:
        raise ValueError("GOTPIC entry must match the reviewed fixed NOR text base")
    if romfs_end > APP_WINDOW_END:
        raise ValueError("ROMFS placement crosses protected NOR boundary")

    nor_path.parent.mkdir(parents=True, exist_ok=True)
    romfs_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    nor_path.write_bytes(nor)
    romfs_path.write_bytes(romfs)
    entry_offset = audit["entry"]
    report = {
        "schema": "lavos-app-xip-nor-fixture-v1",
        "physical_nor_touched": False,
        "binary": {
            "source": str(binary_path),
            "size_bytes": len(binary),
            "sha256": sha256(binary),
            "entry_offset": entry_offset,
            "text_bytes": audit["text_size"],
            "data_bytes": audit["data_size"],
            "bss_bytes": audit["bss_size"],
            "relocation_count": audit["reloc_count"],
            "text_relocations": "same-image absolute text references fixed at reviewed NOR base"
            if gotpic else 0,
            "gotpic": gotpic,
            "flags": audit["flags"],
        },
        "romfs": {
            "path": str(romfs_path),
            "size_bytes": len(romfs),
            "sha256": sha256(romfs),
            "file_path": "/" + APP_PATH,
            "file_data_offset": file_offset,
            "file_size_bytes": file_size,
        },
        "nor": {
            "path": str(nor_path),
            "size_bytes": len(nor),
            "sha256": sha256(nor),
            "base_address": NOR_BASE,
            "window_start_offset": APP_WINDOW_START,
            "window_end_offset_exclusive": APP_WINDOW_END,
            "window_size_bytes": APP_WINDOW_END - APP_WINDOW_START,
            "romfs_start_address": NOR_BASE + APP_WINDOW_START,
            "romfs_end_address_exclusive": NOR_BASE + romfs_end,
            "file_start_address": NOR_BASE + file_nor_offset,
            "file_end_address_exclusive": NOR_BASE + file_end,
            "expected_text_start_address": NOR_BASE + file_nor_offset + 64,
            "expected_entry_address": NOR_BASE + file_nor_offset + entry_offset,
            "protected_region_overlap": False,
        },
    }
    manifest_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n",
                             encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("nor", type=Path)
    parser.add_argument("--romfs", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = build(args.binary, args.nor, args.romfs, args.manifest)
    except (OSError, ValueError) as exc:
        print("build_app_xip_nor_fixture: " + str(exc), file=sys.stderr)
        return 1
    print("ROMFS %d B sha256=%s" %
          (report["romfs"]["size_bytes"], report["romfs"]["sha256"]))
    print("NOR %d B sha256=%s" %
          (report["nor"]["size_bytes"], report["nor"]["sha256"]))
    print("entry=0x%08x file=0x%08x..0x%08x" %
          (report["nor"]["expected_entry_address"],
           report["nor"]["file_start_address"],
           report["nor"]["file_end_address_exclusive"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
