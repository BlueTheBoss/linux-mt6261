#!/usr/bin/env python3
"""Build deterministic MBR-partitioned synthetic SD images for filesystem testing.

Never touches physical block devices. Supports romfs, ext2, and vfat.
"""

import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mkromfs  # noqa: E402


SECTOR_SIZE = 512


def _make_mbr(part_start_lba: int, part_sectors: int, part_type: int) -> bytes:
    mbr = bytearray(SECTOR_SIZE)
    # Partition 1 entry at offset 446 (0x1BE).
    struct.pack_into(
        "<BBBBBBBBII",
        mbr,
        446,
        0x00,  # inactive
        0x00, 0x02, 0x00,  # CHS start (dummy)
        part_type,
        0xFF, 0xFF, 0xFF,  # CHS end (dummy)
        part_start_lba,
        part_sectors,
    )
    mbr[510] = 0x55
    mbr[511] = 0xAA
    return bytes(mbr)


def populate_fixture_tree(root: Path) -> dict:
    """Create deterministic test files covering sector/block boundaries and nesting."""
    (root / "etc").mkdir(parents=True, exist_ok=True)
    (root / "data" / "sub").mkdir(parents=True, exist_ok=True)
    files = {
        "empty.txt": b"",
        "hello.txt": b"LavOS Stage 3A filesystem verification\n",
        "etc/version": b"lavos-3a-v1\n",
        "data/sector_span.bin": bytes((i * 29 + 7) & 0xFF for i in range(1024)),
        "data/sub/block_span.bin": bytes((i * 53 + 17) & 0xFF for i in range(9000)),
    }
    manifest = {}
    for rel, content in sorted(files.items()):
        dest = root / rel
        dest.write_bytes(content)
        manifest[rel] = {
            "size": len(content),
            "sha256": hashlib.sha256(content).hexdigest(),
        }
    return manifest


def build_partitioned_sd(fs_type: str, output: Path, total_sectors: int = 2048,
                         part_start_lba: int = 64, manifest_out: Path = None) -> dict:
    if total_sectors < 1024 or total_sectors % 1024 != 0:
        raise ValueError("total_sectors must be a multiple of 1024 for synthetic CSD v2")
    part_sectors = total_sectors - part_start_lba
    if part_sectors < 256:
        raise ValueError("partition too small")

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        tree_dir = tmp_path / "tree"
        tree_dir.mkdir()
        files_manifest = populate_fixture_tree(tree_dir)

        part_img = tmp_path / f"part.{fs_type}"
        if fs_type == "romfs":
            part_type = 0x83
            tree = mkromfs.load_directory_tree(tree_dir)
            raw = mkromfs.build_romfs_from_tree(tree, volume_name="lavos-romfs")
            if len(raw) > part_sectors * SECTOR_SIZE:
                raise ValueError("romfs image exceeds partition size")
            part_img.write_bytes(raw + b"\x00" * (part_sectors * SECTOR_SIZE - len(raw)))
        elif fs_type == "ext2":
            part_type = 0x83
            part_img.write_bytes(b"\x00" * (part_sectors * SECTOR_SIZE))
            subprocess.run(
                ["mke2fs", "-q", "-t", "ext2", "-b", "1024", "-L", "lavos-ext2",
                 "-O", "^has_journal,^resize_inode,^ext_attr",
                 "-d", str(tree_dir), str(part_img)],
                check=True,
            )
        elif fs_type == "vfat":
            part_type = 0x06
            part_img.write_bytes(b"\x00" * (part_sectors * SECTOR_SIZE))
            subprocess.run(
                ["mkfs.vfat", "-F", "12", "-n", "LAVOSVFAT", str(part_img)],
                check=True,
                stdout=subprocess.DEVNULL,
            )
        else:
            raise ValueError(f"unsupported fs_type: {fs_type}")

        disk = bytearray(total_sectors * SECTOR_SIZE)
        disk[0:SECTOR_SIZE] = _make_mbr(part_start_lba, part_sectors, part_type)
        part_bytes = part_img.read_bytes()
        offset = part_start_lba * SECTOR_SIZE
        disk[offset:offset + len(part_bytes)] = part_bytes

        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(bytes(disk))

    report = {
        "schema": "lavos-fs-fixture-v1",
        "fs_type": fs_type,
        "image_path": str(output),
        "total_sectors": total_sectors,
        "sector_size": SECTOR_SIZE,
        "image_bytes": len(disk),
        "image_sha256": hashlib.sha256(disk).hexdigest(),
        "partition_1": {
            "start_lba": part_start_lba,
            "sectors": part_sectors,
            "mbr_type": f"0x{part_type:02x}",
        },
        "files": files_manifest,
    }
    if manifest_out is not None:
        manifest_out.parent.mkdir(parents=True, exist_ok=True)
        manifest_out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fs_type", choices=("romfs", "ext2", "vfat"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--total-sectors", type=int, default=2048)
    parser.add_argument("--part-start-lba", type=int, default=64)
    parser.add_argument("--manifest", type=Path)
    args = parser.parse_args(argv)
    report = build_partitioned_sd(
        args.fs_type, args.output, args.total_sectors, args.part_start_lba, args.manifest
    )
    print(f"built {args.fs_type} fixture: {args.output} ({report['image_bytes']} B, sha256={report['image_sha256'][:16]}...)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
