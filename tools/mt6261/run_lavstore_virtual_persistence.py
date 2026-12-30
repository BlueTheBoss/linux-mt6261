#!/usr/bin/env python3
"""Exercise the real LavStore code in a native Linux guest across two boots.

All SD writes are directed to a disposable host-file-backed virtual SD image
under build/out. No physical device path is opened.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/mt6261"))
from run_virtual_ext2_reboot import run_guest  # noqa: E402


def build(build_dir: Path, jobs: int) -> None:
    probe = build_dir / "lavstore_ext2_probe.bflt"
    initramfs = build_dir / "initramfs.list"
    env = os.environ.copy()
    env["CROSS_COMPILE"] = "arm-none-eabi-"
    env["LAVOS_SYSROOT"] = str(ROOT / "build/toolchain-nommu/sysroot")
    subprocess.run([
        str(ROOT / "tools/mt6261/toolchain/lavos-cc"), "-s", "16384",
        "-I", str(ROOT / "userspace/lavshell/include"),
        "-o", str(probe),
        str(ROOT / "tools/mt6261/userspace/lavstore_ext2_probe.c"),
        str(ROOT / "userspace/lavshell/src/lavstore.c"),
    ], cwd=ROOT, env=env, check=True)
    initramfs.write_text(
        "dir /dev 0755 0 0\n"
        "dir /mnt 0755 0 0\n"
        "dir /proc 0555 0 0\n"
        "dir /sys 0555 0 0\n"
        f"file /init {probe} 0755 0 0\n",
        encoding="utf-8",
    )
    subprocess.run([
        "make", "build",
        f"CONFIG={ROOT / 'configs/mt6261_virt_sd_rw_defconfig'}",
        f"BUILD_DIR={build_dir}", f"MT6261_BUILD_DIR={build_dir}",
        f"MT6261_INITRAMFS_LIST={initramfs}", f"JOBS={jobs}",
    ], cwd=ROOT, env=env, check=True)


def host_oracle(disk: Path, build_dir: Path) -> dict:
    offset = 64 * 512
    partition = build_dir / "lavstore-host-oracle.ext2"
    partition.write_bytes(disk.read_bytes()[offset:])
    check = subprocess.run(
        ["e2fsck", "-fn", str(partition)], capture_output=True, text=True,
    )
    if check.returncode != 0:
        raise RuntimeError(f"e2fsck failed ({check.returncode}): {check.stdout}\n{check.stderr}")
    expected = {
        "/settings.kv": b"theme=paper\nclock_24h=1\nkey_repeat_ms=375\n",
        "/notes/one.txt": b"LavStore survived a virtual Linux reboot.\n",
        "/notes/copy.txt": b"LavStore survived a virtual Linux reboot.\n",
    }
    hashes = {}
    for path, content in expected.items():
        result = subprocess.run(
            ["debugfs", "-R", f"cat {path}", str(partition)],
            capture_output=True,
        )
        if result.returncode != 0 or result.stdout != content:
            raise RuntimeError(f"debugfs readback mismatch for {path}")
        hashes[path] = hashlib.sha256(content).hexdigest()
    return {
        "e2fsck_returncode": check.returncode,
        "e2fsck_summary": check.stdout.splitlines()[-1] if check.stdout.splitlines() else "",
        "verified_file_sha256": hashes,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-dir", type=Path,
                        default=ROOT / "build/out/lavstore-virt-persistence")
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--instructions", type=int, default=65_000_000)
    parser.add_argument("--result", type=Path)
    args = parser.parse_args(argv)
    if args.jobs < 1 or args.instructions < 1:
        parser.error("--jobs and --instructions must be positive")
    build_dir = args.build_dir.resolve()
    build_dir.mkdir(parents=True, exist_ok=True)
    disk = build_dir / "disposable-sd.ext2.img"
    subprocess.run([
        sys.executable, str(ROOT / "tools/mt6261/build_ext2_fixture.py"),
        str(disk), "--total-sectors", "4096",
        "--manifest", str(build_dir / "disposable-sd.manifest.json"),
    ], cwd=ROOT, check=True, capture_output=True, text=True)
    build(build_dir, args.jobs)

    first = run_guest(build_dir, disk, args.instructions, readonly=False,
                      log_prefix="LAVSTORE-EXT2:")
    if first["error"] is not None or not any(
            "LAVSTORE-EXT2: PASS" in line for line in first["guest_lines"]):
        raise RuntimeError(f"first LavStore guest boot failed: {first}")
    second = run_guest(build_dir, disk, args.instructions, readonly=False,
                       log_prefix="LAVSTORE-EXT2:")
    if second["error"] is not None or not any(
            "reboot settings and notes persisted" in line
            for line in second["guest_lines"]):
        raise RuntimeError(f"second LavStore guest boot failed: {second}")

    image = build_dir / "arch/arm/boot/Image"
    report = {
        "schema": "lavos-lavstore-virtual-ext2-persistence-v1",
        "source_revision": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "probe_source": "tools/mt6261/userspace/lavstore_ext2_probe.c",
        "lavstore_source": "userspace/lavshell/src/lavstore.c",
        "image": {
            "path": str(image.relative_to(ROOT)),
            "bytes": image.stat().st_size,
            "sha256": hashlib.sha256(image.read_bytes()).hexdigest(),
        },
        "sd_image": {
            "path": str(disk.relative_to(ROOT)),
            "bytes": disk.stat().st_size,
            "sha256": hashlib.sha256(disk.read_bytes()).hexdigest(),
            "physical_device_writes": False,
        },
        "first_cold_boot": first,
        "second_cold_boot_same_sd_image": second,
        "host_oracle": host_oracle(disk, build_dir),
        "hardware_verified": False,
    }
    out = args.result or (build_dir / "lavstore-persistence.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "report": str(out),
        "image_sha256": report["image"]["sha256"],
        "sd_image_sha256": report["sd_image"]["sha256"],
        "first_boot_instructions": first["instruction_count"],
        "second_boot_instructions": second["instruction_count"],
        "cmd24_first_boot": first["cmd24_count"],
        "cmd24_second_boot": second["cmd24_count"],
        "host_oracle": report["host_oracle"],
        "hardware_verified": False,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
