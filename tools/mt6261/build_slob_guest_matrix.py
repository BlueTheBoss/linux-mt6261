#!/usr/bin/env python3
"""Build matched SLAB/SLOB and PTY/no-PTY actual guest profiles."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
PREPARED = Path("/tmp/lavos-prepared-linux-3.18.140")
CONFIG = ROOT / "configs/mt6261_hardware_acceptance_defconfig"
INITRAMFS = ROOT / "build/out/mt6261-hardware-acceptance/initramfs.list"
OUT_ROOT = ROOT / "build/out/slob-fourway"
PROFILES = {
    "slab_pty": ("SLAB", True),
    "slab_no_pty": ("SLAB", False),
    "slob_pty": ("SLOB", True),
    "slob_no_pty": ("SLOB", False),
}


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(65536), b""):
            h.update(block)
    return h.hexdigest()


def run(command: list[str], *, cwd: Path, env: dict[str, str], log: Path) -> None:
    completed = subprocess.run(command, cwd=cwd, env=env, text=True,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               check=False)
    log.write_text(completed.stdout, encoding="utf-8")
    if completed.returncode:
        raise RuntimeError(f"command failed ({completed.returncode}); see {log}")


def build(name: str) -> dict:
    allocator, pty = PROFILES[name]
    out = OUT_ROOT / name
    out.mkdir(parents=True, exist_ok=True)
    subprocess.run(["cp", str(CONFIG), str(out / ".config")], check=True)
    config_tool = PREPARED / "scripts/config"
    options = ["--file", str(out / ".config"), "--enable", "MT6261_INITCALL_TRACE",
               "--enable", "BLK_DEV_INITRD", "--set-str", "INITRAMFS_SOURCE",
               str(INITRAMFS), "--enable" if allocator == "SLAB" else "--disable",
               "SLAB", "--enable" if allocator == "SLOB" else "--disable", "SLOB"]
    if pty:
        options += ["--enable", "UNIX98_PTYS", "--enable", "DEVPTS_MULTIPLE_INSTANCES",
                    "--disable", "LEGACY_PTYS"]
    else:
        options += ["--disable", "UNIX98_PTYS", "--disable", "DEVPTS_MULTIPLE_INSTANCES",
                    "--disable", "LEGACY_PTYS"]
    subprocess.run([str(config_tool), *options], check=True)
    env = os.environ.copy()
    env.update({"LC_ALL": "C", "TZ": "UTC", "KBUILD_BUILD_USER": "builder",
                "KBUILD_BUILD_HOST": "mt6261-build",
                "KBUILD_BUILD_TIMESTAMP": "2026-12-23 00:00:00 UTC",
                "KBUILD_BUILD_VERSION": "1", "KCONFIG_NOTIMESTAMP": "1",
                "HOSTCC": "gcc", "HOSTCXX": "g++"})
    prefix = ["make", "-C", str(PREPARED), f"O={out}", "ARCH=arm",
              "CROSS_COMPILE=arm-none-eabi-"]
    run([*prefix, "olddefconfig"], cwd=ROOT, env=env, log=out / "olddefconfig.log")
    run([*prefix, "-j4", "Image"], cwd=ROOT, env=env, log=out / "build.log")
    image = out / "arch/arm/boot/Image"
    return {"profile": name, "allocator": allocator, "pty": pty,
            "image": str(image.relative_to(ROOT)), "sha256": digest(image),
            "image_bytes": image.stat().st_size,
            "config_sha256": digest(out / ".config"),
            "initramfs_sha256": digest(INITRAMFS)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profiles", nargs="*", choices=sorted(PROFILES),
                        default=list(PROFILES))
    args = parser.parse_args()
    if not PREPARED.is_dir() or not INITRAMFS.is_file():
        parser.error("prepared kernel and common HWA initramfs are required")
    old = {}
    manifest_path = OUT_ROOT / "build-manifest.json"
    if manifest_path.exists():
        old = {p["profile"]: p for p in json.loads(manifest_path.read_text())["profiles"]}
    rows = dict(old)
    for name in args.profiles:
        rows[name] = build(name)
    result = {"schema": "lavos-opt06-matched-build-v1",
              "base_config": str(CONFIG.relative_to(ROOT)),
              "initramfs": str(INITRAMFS.relative_to(ROOT)),
              "profiles": [rows[name] for name in sorted(PROFILES) if name in rows]}
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
