#!/usr/bin/env python3
"""Campaign A reproducible matrix builder & measurer (Profiles A..G).

Derives every profile directly from configs/mt6261_lavos_gui_dev_defconfig
without duplicating defconfigs in configs/.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
BASE_CONFIG = ROOT / "configs/mt6261_lavos_gui_dev_defconfig"
PREPARED_SRC = ROOT / "build/prepared/linux-3.18.140"
MATRIX_ROOT = ROOT / "build/out/campaign-a"
USER_DIR = ROOT / "build/out/mt6261-lavos-gui-dev/gui-userspace"
PIC_BFLT = ROOT / "build/out/lavshell-pic-xip.bflt"
XIP_PHYS_ADDR = 0x1000A7B0
XIP_WINDOW_END = 0x10191000
XIP_WINDOW_MAX = XIP_WINDOW_END - XIP_PHYS_ADDR  # 1,599,568 bytes

PROFILES = {
    "A": {"kernel": "RAM", "lavshell": "RAM", "alloc": "SLAB", "cache": False},
    "B": {"kernel": "RAM", "lavshell": "XIP", "alloc": "SLAB", "cache": False},
    "C": {"kernel": "XIP", "lavshell": "RAM", "alloc": "SLAB", "cache": False},
    "D": {"kernel": "XIP", "lavshell": "XIP", "alloc": "SLAB", "cache": False},
    "E": {"kernel": "XIP", "lavshell": "XIP", "alloc": "SLOB", "cache": False},
    "F": {"kernel": "XIP", "lavshell": "XIP", "alloc": "SLAB", "cache": True},
    "G": {"kernel": "XIP", "lavshell": "XIP", "alloc": "SLOB", "cache": True},
}

KBUILD_ENV = {
    **os.environ,
    "LC_ALL": "C",
    "TZ": "UTC",
    "KBUILD_BUILD_USER": "builder",
    "KBUILD_BUILD_HOST": "mt6261-build",
    "KBUILD_BUILD_TIMESTAMP": "2026-12-30 00:00:00 UTC",
    "KBUILD_BUILD_VERSION": "1",
    "KCONFIG_NOTIMESTAMP": "1",
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def ensure_initramfs_list(lavshell_mode: str, gui_xip_init: Path) -> Path:
    if lavshell_mode == "RAM":
        return USER_DIR / "initramfs.list"
    out = MATRIX_ROOT / "initramfs-xip-app.list"
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "dir /dev 0755 0 0",
        "dir /dev/pts 0755 0 0",
        "nod /dev/console 0600 0 0 c 5 1",
        "nod /dev/null 0666 0 0 c 1 3",
        "nod /dev/kmsg 0600 0 0 c 1 11",
        "dir /proc 0555 0 0",
        "dir /sys 0555 0 0",
        "dir /tmp 0777 0 0",
        "dir /apps 0555 0 0",
        "dir /bin 0755 0 0",
        "dir /sbin 0755 0 0",
        f"file /init {gui_xip_init} 0755 0 0",
        f"file /bin/lavsh {USER_DIR / 'lavsh.bflt'} 0755 0 0",
        f"file /bin/lavtime {USER_DIR / 'lavtime.bflt'} 0755 0 0",
        f"file /bin/busybox {USER_DIR / 'busybox.bflt'} 0755 0 0",
        "slink /bin/sh /bin/busybox 0755 0 0",
        "slink /bin/ls /bin/busybox 0755 0 0",
        "slink /bin/cat /bin/busybox 0755 0 0",
        "slink /bin/mount /bin/busybox 0755 0 0",
        "slink /bin/umount /bin/busybox 0755 0 0",
        "slink /bin/ps /bin/busybox 0755 0 0",
        "slink /bin/free /bin/busybox 0755 0 0",
        "slink /bin/df /bin/busybox 0755 0 0",
    ]
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def parse_size(vmlinux: Path) -> dict:
    raw = subprocess.check_output(["arm-none-eabi-size", str(vmlinux)], text=True)
    fields = raw.splitlines()[1].split()
    return {
        "text": int(fields[0]),
        "data": int(fields[1]),
        "bss": int(fields[2]),
        "dec": int(fields[3]),
    }


def find_symbol(vmlinux: Path, name: str) -> int | None:
    raw = subprocess.check_output(["arm-none-eabi-nm", str(vmlinux)], text=True)
    for line in raw.splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[2] == name:
            return int(parts[0], 16)
    return None


def configure_and_build(name: str, jobs: int, gui_xip_init: Path) -> dict:
    spec = PROFILES[name]
    bdir = MATRIX_ROOT / f"profile-{name}"
    bdir.mkdir(parents=True, exist_ok=True)
    cfg_file = bdir / ".config"
    shutil.copyfile(BASE_CONFIG, cfg_file)
    cfg_tool = PREPARED_SRC / "scripts/config"
    initramfs_list = ensure_initramfs_list(spec["lavshell"], gui_xip_init)

    def cfg(*args: str) -> None:
        subprocess.run([str(cfg_tool), "--file", str(cfg_file), *args], check=True)

    cfg("--enable", "BLK_DEV_INITRD", "--set-str", "INITRAMFS_SOURCE", str(initramfs_list))

    if spec["kernel"] == "XIP":
        cfg("--enable", "XIP_KERNEL", "--set-val", "XIP_PHYS_ADDR", f"0x{XIP_PHYS_ADDR:x}")
    else:
        cfg("--disable", "XIP_KERNEL")

    if spec["lavshell"] == "XIP":
        cfg("--enable", "MT6261_APP_XIP_NOR", "--enable", "ROMFS_FS", "--enable", "ROMFS_ON_MTD")
    else:
        cfg("--disable", "MT6261_APP_XIP_NOR")

    if spec["alloc"] == "SLOB":
        cfg("--disable", "SLAB", "--enable", "SLOB")
    else:
        cfg("--enable", "SLAB", "--disable", "SLOB")

    if spec["cache"]:
        cfg("--enable", "MT6261_AHB_CACHE_MPU")
    else:
        cfg("--disable", "MT6261_AHB_CACHE_MPU")

    kmake = [
        "make", "-C", str(PREPARED_SRC), f"O={bdir}",
        "ARCH=arm", "CROSS_COMPILE=arm-none-eabi-",
        "HOSTCC=gcc", "HOSTCXX=g++",
    ]
    subprocess.run([*kmake, "olddefconfig"], env=KBUILD_ENV, check=True, stdout=subprocess.DEVNULL)

    for sub in ("asm", "uapi/asm"):
        src_d = PREPARED_SRC / "arch/arm/include/generated" / sub
        dst_d = bdir / "arch/arm/include/generated" / sub
        dst_d.mkdir(parents=True, exist_ok=True)
        if src_d.is_dir():
            for item in src_d.iterdir():
                if item.is_file():
                    shutil.copy2(item, dst_d / item.name)

    target = "xipImage" if spec["kernel"] == "XIP" else "Image"
    subprocess.run([*kmake, "prepare"], env=KBUILD_ENV, check=True, stdout=subprocess.DEVNULL)
    subprocess.run([*kmake, f"-j{jobs}", target], env=KBUILD_ENV, check=True)

    img_path = bdir / "arch/arm/boot" / target
    vmlinux = bdir / "vmlinux"
    sizes = parse_size(vmlinux)
    sdata = find_symbol(vmlinux, "_sdata")
    end_sym = find_symbol(vmlinux, "_end")
    img_bytes = img_path.stat().st_size
    ram_residency = (end_sym - sdata) if (spec["kernel"] == "XIP" and sdata and end_sym) else (end_sym - 0x8000 if end_sym else None)

    fits_xip = (img_bytes <= XIP_WINDOW_MAX) if spec["kernel"] == "XIP" else None
    app_mmap = 61440 if spec["lavshell"] == "XIP" else 258048
    app_order = 4 if spec["lavshell"] == "XIP" else 6

    rec = {
        "profile": name,
        "spec": spec,
        "target": target,
        "image_path": str(img_path.relative_to(ROOT)),
        "image_bytes": img_bytes,
        "image_sha256": sha256_file(img_path),
        "vmlinux_sizes": sizes,
        "kernel_ram_residency_bytes": ram_residency,
        "xip_window_max_bytes": XIP_WINDOW_MAX if spec["kernel"] == "XIP" else None,
        "xip_window_headroom_bytes": (XIP_WINDOW_MAX - img_bytes) if spec["kernel"] == "XIP" else None,
        "fits_xip_window": fits_xip,
        "lavshell_mmap_bytes": app_mmap,
        "lavshell_buddy_order": app_order,
    }
    (bdir / "profile-summary.json").write_text(json.dumps(rec, indent=2) + "\n", encoding="utf-8")
    return rec


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profiles", nargs="+", default=list(PROFILES.keys()), choices=list(PROFILES.keys()))
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--out", type=Path, default=MATRIX_ROOT / "matrix-results.json")
    args = parser.parse_args()

    gui_xip_init = MATRIX_ROOT / "gui_xip_init.bflt"
    gui_xip_init.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([
        str(ROOT / "tools/mt6261/toolchain/lavos-cc"),
        "-s", "16384", "-o", str(gui_xip_init),
        str(ROOT / "tools/mt6261/userspace/gui_xip_init.c"),
    ], check=True)

    results = []
    for p in args.profiles:
        print(f"=== BUILDING PROFILE {p}: {PROFILES[p]} ===", flush=True)
        rec = configure_and_build(p, args.jobs, gui_xip_init)
        results.append(rec)
        print(json.dumps(rec, indent=2), flush=True)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps({"profiles": results}, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
