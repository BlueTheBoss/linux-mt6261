#!/usr/bin/env python3
"""Create a disposable MBR-partitioned virtual SD image containing an ext2 fs.

Used strictly for LavEmu Gate C virtual writable-storage acceptance and Gate D
LavVM testing on host files. Never touches physical block devices or SD cards.
"""

import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile


def _build_mbr(start_lba: int, sectors: int, type_byte: int = 0x83) -> bytes:
    mbr = bytearray(512)
    # Partition 1 entry at offset 446 (16 bytes)
    mbr[446:462] = struct.pack(
        "<BBBBBBBBII",
        0x00, 0x01, 0x01, 0x00, type_byte, 0xFE, 0xFF, 0xFF,
        start_lba, sectors,
    )
    mbr[510:512] = b"\x55\xaa"
    return bytes(mbr)


def build_ext2_disk(output: Path, total_sectors: int = 4096,
                    part_start_lba: int = 64,
                    label: str = "lavos-data",
                    manifest_out: Path | None = None) -> dict:
    if total_sectors <= part_start_lba + 256:
        raise ValueError("total_sectors too small for ext2 partition")
    part_sectors = total_sectors - part_start_lba
    part_bytes = part_sectors * 512

    with tempfile.TemporaryDirectory() as tmp:
        seed = Path(tmp) / "seed"
        seed.mkdir()
        (seed / "hello.txt").write_text("lavos-ext2-seed-ok\n", encoding="utf-8")
        (seed / "keep.bin").write_bytes(
            bytes((i * 41 + 7) & 0xFF for i in range(1024))
        )
        part_img = Path(tmp) / "part.ext2"
        part_img.write_bytes(bytes(part_bytes))
        subprocess.run(
            [
                "mke2fs", "-q", "-t", "ext2", "-b", "1024",
                "-L", label, "-d", str(seed), str(part_img),
            ],
            check=True,
        )
        subprocess.run(["e2fsck", "-fn", str(part_img)], check=True)
        part_data = part_img.read_bytes()

    disk = bytearray(total_sectors * 512)
    disk[0:512] = _build_mbr(part_start_lba, part_sectors, type_byte=0x83)
    offset = part_start_lba * 512
    disk[offset:offset + len(part_data)] = part_data
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(disk)
    digest = hashlib.sha256(disk).hexdigest()
    result = {
        "schema": "lavos-virtual-ext2-disk-v1",
        "image": str(output),
        "label": label,
        "fs_type": "ext2",
        "total_sectors": total_sectors,
        "part_start_lba": part_start_lba,
        "part_sectors": part_sectors,
        "disk_bytes": len(disk),
        "disk_sha256": digest,
        "physical_device_writes": False,
    }
    if manifest_out is not None:
        manifest_out.parent.mkdir(parents=True, exist_ok=True)
        manifest_out.write_text(json.dumps(result, indent=2) + "\n",
                                encoding="utf-8")
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--total-sectors", type=int, default=4096)
    parser.add_argument("--label", default="lavos-data")
    parser.add_argument("--manifest", type=Path)
    args = parser.parse_args(argv)
    res = build_ext2_disk(args.output, args.total_sectors,
                          label=args.label, manifest_out=args.manifest)
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
