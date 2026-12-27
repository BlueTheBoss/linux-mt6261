#!/usr/bin/env python3
"""Deterministic Stage 3D LavOS ROMFS rootfs builder (MBR-partitioned SD image).

Produces:
  - <output>               MBR-partitioned synthetic SD image with ROMFS partition 1
  - <output>.manifest.json Deterministic file manifest with sizes and SHA-256 digests
"""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
from pathlib import PurePosixPath

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_fs_fixture  # noqa: E402
import mkromfs  # noqa: E402


def build_rootfs(output: Path, bins: dict, version: str = "lavos-stage3d-v1",
                 total_sectors: int = 2048, part_start_lba: int = 64,
                 manifest_out: Path = None, symlinks: dict = None,
                 provenance: dict = None) -> dict:
    part_sectors = total_sectors - part_start_lba
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "rootfs"
        for sub in ("bin", "etc", "dev", "dev/pts", "proc", "sys", "mnt", "tmp", "apps", "data"):
            (root / sub).mkdir(parents=True, exist_ok=True)

        (root / "etc" / "version").write_text(f"{version}\n", encoding="utf-8")
        (root / "etc" / "motd").write_text(
            "LavOS Stage 3D SD-backed ROMFS rootfs (read-only)\n", encoding="utf-8"
        )
        (root / "etc" / "fstab").write_text(
            "devtmpfs /dev devtmpfs defaults 0 0\n"
            "devpts /dev/pts devpts mode=620 0 0\n"
            "proc /proc proc defaults 0 0\n"
            "sysfs /sys sysfs defaults 0 0\n"
            "/dev/mmcblk0p1 / romfs ro 0 0\n"
            "tmpfs /tmp tmpfs size=262144 0 0\n",
            encoding="utf-8",
        )

        file_manifest = {}
        for rel_dest, src_path in sorted(bins.items()):
            rel = PurePosixPath(rel_dest)
            if rel.is_absolute() or not rel.parts or any(p in (".", "..") for p in rel.parts):
                raise ValueError(f"unsafe rootfs destination: {rel_dest!r}")
            src = Path(src_path)
            if not src.is_file():
                raise FileNotFoundError(f"missing rootfs binary: {src}")
            dst = root / rel_dest
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
            dst.chmod(0o755)
            data = dst.read_bytes()
            file_manifest[rel_dest] = {
                "type": "file",
                "size": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
                "mode": "0755",
                "executable_format": (
                    "bFLT v%d" % int.from_bytes(data[4:8], "big")
                    if data[:4] == b"bFLT" and len(data) >= 8 else "unknown"
                ),
                "provenance": (provenance or {}).get(rel_dest, "caller-provided build artifact"),
            }

        for rel_dest, target in sorted((symlinks or {}).items()):
            rel = PurePosixPath(rel_dest)
            target_path = PurePosixPath(target)
            if rel.is_absolute() or not rel.parts or any(p in (".", "..") for p in rel.parts):
                raise ValueError(f"unsafe rootfs symlink destination: {rel_dest!r}")
            if target_path.is_absolute() or not target_path.parts or any(
                    p in (".", "..") for p in target_path.parts):
                raise ValueError(f"unsafe rootfs symlink target: {target!r}")
            if rel_dest in file_manifest:
                raise ValueError(f"duplicate rootfs destination: {rel_dest}")
            dst = root / rel_dest
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.symlink_to(target)
            target_bytes = target.encode("utf-8")
            file_manifest[rel_dest] = {
                "type": "symlink",
                "target": target,
                "target_sha256": hashlib.sha256(target_bytes).hexdigest(),
                "mode": "0777",
                "executable_format": "symlink",
            }

        for rel in ("etc/version", "etc/motd", "etc/fstab"):
            data = (root / rel).read_bytes()
            file_manifest[rel] = {
                "type": "file",
                "size": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
                "mode": "0644",
                "executable_format": "text",
                "provenance": "deterministic rootfs generator",
            }

        for path in sorted(root.rglob("*")):
            if path.is_dir() and not path.is_symlink():
                rel = path.relative_to(root).as_posix()
                file_manifest[rel] = {
                    "type": "directory",
                    "mode": "0755",
                    "executable_format": "directory",
                    "provenance": "deterministic rootfs generator",
                }

        tree = mkromfs.load_directory_tree(root)
        romfs_bytes = mkromfs.build_romfs_from_tree(tree, volume_name="lavos-root")
        if len(romfs_bytes) > part_sectors * 512:
            raise ValueError(
                f"ROMFS rootfs ({len(romfs_bytes)} B) exceeds partition ({part_sectors * 512} B)"
            )

        disk = bytearray(total_sectors * 512)
        disk[0:512] = build_fs_fixture._make_mbr(part_start_lba, part_sectors, 0x83)
        off = part_start_lba * 512
        disk[off:off + len(romfs_bytes)] = romfs_bytes

        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(bytes(disk))

    manifest = {
        "schema": "lavos-rootfs-v1",
        "version": version,
        "fs_type": "romfs",
        "image_path": str(output),
        "build_provenance": provenance or {},
        "romfs_bytes": len(romfs_bytes),
        "total_sectors": total_sectors,
        "disk_bytes": len(disk),
        "disk_sha256": hashlib.sha256(disk).hexdigest(),
        "partition_1": {
            "start_lba": part_start_lba,
            "sectors": part_sectors,
            "mbr_type": "0x83",
        },
        "files": file_manifest,
    }
    if manifest_out is not None:
        manifest_out.parent.mkdir(parents=True, exist_ok=True)
        manifest_out.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return manifest


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--bin", action="append", default=[], metavar="REL=PATH")
    parser.add_argument("--symlink", action="append", default=[], metavar="REL=TARGET")
    parser.add_argument("--version", default="lavos-stage3d-v1")
    parser.add_argument("--total-sectors", type=int, default=2048)
    parser.add_argument("--manifest", type=Path)
    args = parser.parse_args(argv)
    bins = {}
    for spec in args.bin:
        rel, path = spec.split("=", 1)
        bins[rel] = path
    symlinks = {}
    for spec in args.symlink:
        rel, target = spec.split("=", 1)
        symlinks[rel] = target
    manifest = build_rootfs(args.output, bins, args.version, args.total_sectors,
                            manifest_out=args.manifest, symlinks=symlinks)
    print(f"built rootfs {args.output}: romfs={manifest['romfs_bytes']} B disk={manifest['disk_bytes']} B sha256={manifest['disk_sha256'][:16]}...")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
