#!/usr/bin/env python3
"""Build a GFH-wrapped MT6261 persistent Linux boot image for slot 0x00A000..0x1FC000.

Reads ONLY the 0x5B0-byte unsigned PRIMARY_MAUI GFH header from a private local
handset backup (never copied into Git), appends the compiled nor_boot_stub.bin
(with patched image length and CRC32) and raw Linux Image, updates
FILE_INFO.file_len, and validates the output structurally via gfh_audit.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gfh_audit

GFH_OFFSET = 0x00A000
GFH_SIZE = 0x5B0
LOAD_ADDR = 0x1000A000
SLOT_END = 0x1FC000
SLOT_MAX_LEN = SLOT_END - GFH_OFFSET  # 0x1F2000 (2,039,808 bytes)
LAVN_MAGIC = 0x4C41564E


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def build_package(backup: Path, stub_bin: Path, image_bin: Path,
                  out_bin: Path, out_manifest: Path) -> dict:
    with backup.open("rb") as f:
        f.seek(GFH_OFFSET)
        hdr = bytearray(f.read(GFH_SIZE))
    if len(hdr) != GFH_SIZE:
        raise ValueError(f"{backup}: truncated GFH header ({len(hdr)} < {GFH_SIZE})")
    if bytes(hdr[0:4]) != b"MMM\x01" or bytes(hdr[8:17]) != b"FILE_INFO":
        raise ValueError(f"{backup}: invalid GFH FILE_INFO signature at 0x{GFH_OFFSET:x}")
    if hdr[0x1B] != 0:
        raise ValueError(f"{backup}: expected unsigned sig_type=0, got {hdr[0x1B]}")
    load_addr, stock_len = struct.unpack_from("<II", hdr, 0x1C)
    hdr_off = struct.unpack_from("<I", hdr, 0x28)[0]
    jump_off = struct.unpack_from("<I", hdr, 0x30)[0]
    if load_addr != LOAD_ADDR or hdr_off != GFH_SIZE or jump_off != GFH_SIZE:
        raise ValueError(
            f"unexpected GFH geometry: load=0x{load_addr:08x} off=0x{hdr_off:x} jump=0x{jump_off:x}")
    if not (GFH_SIZE <= stock_len <= 0x400000):
        raise ValueError(f"implausible stock_len=0x{stock_len:x}")

    stub = bytearray(stub_bin.read_bytes())
    if len(stub) < 20 or len(stub) % 4 != 0:
        raise ValueError(f"stub length {len(stub)} invalid (must be >=20 and 4-byte aligned)")
    entry_word = struct.unpack_from("<I", stub, 0)[0]
    if ((entry_word >> 25) & 7) != 5:
        raise ValueError(f"stub entry 0x{entry_word:08x} is not an ARM branch")
    meta_off = len(stub) - 16
    if struct.unpack_from("<I", stub, meta_off)[0] != LAVN_MAGIC:
        raise ValueError("stub missing trailing LAVN boot_meta header")

    image = image_bin.read_bytes()
    if len(image) < 4:
        raise ValueError("Linux Image is empty")
    img_crc = zlib.crc32(image) & 0xFFFFFFFF
    pad = (-len(image)) & 3
    padded_image = image + (b"\x00" * pad)

    struct.pack_into("<III", stub, meta_off + 4, len(image), img_crc, 0)

    total_len = len(hdr) + len(stub) + len(padded_image)
    if total_len > SLOT_MAX_LEN:
        raise ValueError(
            f"wrapped image ({total_len} B) exceeds 0x00A000..0x1FC000 slot ({SLOT_MAX_LEN} B)")

    struct.pack_into("<I", hdr, 0x20, total_len)

    out_bin.parent.mkdir(parents=True, exist_ok=True)
    blob = bytes(hdr) + bytes(stub) + padded_image
    out_bin.write_bytes(blob)

    audit = gfh_audit.audit(out_bin)
    if not audit["structurally_valid"] or not audit["entry_is_arm_branch"]:
        raise ValueError(f"GFH audit failed: {audit}")

    manifest = {
        "schema": "lavos-persistent-gfh-v1",
        "slot_offset": f"0x{GFH_OFFSET:06x}",
        "slot_end": f"0x{SLOT_END:06x}",
        "slot_max_bytes": SLOT_MAX_LEN,
        "headroom_bytes": SLOT_MAX_LEN - total_len,
        "gfh_header_bytes": len(hdr),
        "stub_bytes": len(stub),
        "image_bytes": len(image),
        "image_padded_bytes": len(padded_image),
        "image_crc32": f"{img_crc:08x}",
        "image_sha256": sha256(image),
        "stub_sha256": sha256(bytes(stub)),
        "total_bytes": total_len,
        "output_sha256": sha256(blob),
        "output_path": str(out_bin),
        "load_addr": audit["load_addr"],
        "entry_addr": audit["entry_addr"],
        "entry_word": audit["entry_word"],
        "hardware_verified": False,
        "notes": [
            "GFH header bytes are sourced from the private local handset backup at build time and NOT committed to Git.",
            "Physical programming requires PB-08 preflight verification and explicit supervised operation."
        ],
    }
    out_manifest.parent.mkdir(parents=True, exist_ok=True)
    out_manifest.write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backup", required=True, type=Path)
    parser.add_argument("--stub", required=True, type=Path)
    parser.add_argument("--image", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--manifest", required=True, type=Path)
    args = parser.parse_args()
    manifest = build_package(args.backup, args.stub, args.image, args.out, args.manifest)
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
