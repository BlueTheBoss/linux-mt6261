#!/usr/bin/env python3
"""Build and run LavVM's 8 MiB probe on disposable virtual ext2 storage."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_ext2_fixture import build_ext2_disk  # noqa: E402
from run_virtual_ext2_reboot import run_guest  # noqa: E402


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-dir", type=Path,
                        default=ROOT / "build/out/lavvm-large-virtual")
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--instructions", type=int, default=55_000_000)
    args = parser.parse_args()
    if args.jobs < 1 or args.instructions < 1:
        parser.error("--jobs and --instructions must be positive")
    build = args.build_dir.resolve()
    build.mkdir(parents=True, exist_ok=True)
    probe = build / "lavvm_large_probe.bflt"
    initramfs = build / "initramfs.list"
    disk = build / "disposable-sd.img"
    env = os.environ.copy()
    env["CROSS_COMPILE"] = "arm-none-eabi-"
    env["LAVOS_SYSROOT"] = str(ROOT / "build/toolchain-nommu/sysroot")

    subprocess.run([
        str(ROOT / "tools/mt6261/toolchain/lavos-cc"), "-s", "16384",
        "-I", str(ROOT / "userspace/lavvm"), "-o", str(probe),
        str(ROOT / "tools/mt6261/userspace/lavvm_large_probe.c"),
        str(ROOT / "userspace/lavvm/lavvm.c"),
    ], cwd=ROOT, env=env, check=True)
    initramfs.write_text(
        "dir /dev 0755 0 0\n"
        "dir /mnt 0755 0 0\n"
        "dir /proc 0555 0 0\n"
        "dir /sys 0555 0 0\n"
        f"file /init {probe} 0755 0 0\n",
        encoding="utf-8",
    )
    build_ext2_disk(disk, total_sectors=131072,
                    manifest_out=build / "disposable-sd.json")
    subprocess.run([
        "make", "build", f"CONFIG={ROOT / 'configs/mt6261_virt_sd_rw_defconfig'}",
        f"BUILD_DIR={build}", f"MT6261_BUILD_DIR={build}",
        f"MT6261_INITRAMFS_LIST={initramfs}", f"JOBS={args.jobs}",
    ], cwd=ROOT, env=env, check=True)

    guest = run_guest(build, disk, args.instructions, readonly=False,
                      log_prefix="LAVVM-8M-3E:")
    lines = [line for line in guest["guest_lines"] if "LAVVM-8M-3E:" in line]
    if guest["error"] or not any("LAVVM-8M-3E: PASS" in line for line in lines):
        raise RuntimeError(f"LavVM guest acceptance failed: {guest}")

    partition = build / "host-oracle.ext2"
    partition.write_bytes(disk.read_bytes()[64 * 512:])
    fsck = subprocess.run(["e2fsck", "-fn", str(partition)],
                          capture_output=True, text=True)
    stat = subprocess.run(["debugfs", "-R", "stat /lavvm_8m.bin", str(partition)],
                          capture_output=True, text=True)
    if fsck.returncode != 0 or stat.returncode != 0 or "Size: 8388608" not in stat.stdout:
        raise RuntimeError("virtual ext2 integrity or 8 MiB backing-file check failed")

    report = {
        "schema": "lavos-lavvm-large-virtual-v1",
        "hardware_verified": False,
        "instruction_budget": args.instructions,
        "kernel_sha256": sha256(build / "arch/arm/boot/Image"),
        "probe_sha256": sha256(probe),
        "sd_image_sha256": sha256(disk),
        "sd_image_bytes": disk.stat().st_size,
        "guest": {
            "instruction_count": guest["instruction_count"],
            "error": guest["error"],
            "cmd17_count": guest["cmd17_count"],
            "cmd24_count": guest["cmd24_count"],
            "lavvm_lines": lines,
        },
        "host_oracle": {
            "e2fsck_returncode": fsck.returncode,
            "e2fsck_summary": fsck.stdout.splitlines()[-1] if fsck.stdout.splitlines() else "",
            "backing_file_size_bytes": 8388608,
        },
    }
    output = build / "lavvm-large-virtual.json"
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "report": str(output.relative_to(ROOT)),
        "instruction_count": guest["instruction_count"],
        "cmd17_count": guest["cmd17_count"],
        "cmd24_count": guest["cmd24_count"],
        "lavvm_lines": lines,
        "e2fsck_summary": report["host_oracle"]["e2fsck_summary"],
        "hardware_verified": False,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
