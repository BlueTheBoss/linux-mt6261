#!/usr/bin/env python3
"""Check native GUI startup with absent, invalid and read-only virtual SD media."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

from build_ext2_fixture import build_ext2_disk
from run_virtual_ext2_reboot import run_guest

ROOT = Path(__file__).resolve().parents[2]
BUILD = ROOT / "build/out/gui-sd-fallback"
PROFILE = ROOT / "configs/mt6261_lavos_gui_virt_sd_rw_defconfig"
CASES = {
    "absent": "no SD partition; using volatile data fallback",
    "invalid": "SD filesystem unsupported or invalid",
    "readonly": "SD ext filesystem mounted read-only at /mnt/sd",
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build():
    config = BUILD / "ro_defconfig"
    config.write_text(PROFILE.read_text().replace(
        "CONFIG_MMC_MT6261_VIRT_RW=y", "# CONFIG_MMC_MT6261_VIRT_RW is not set"))
    subprocess.run(["make", "gui-userspace", f"MT6261_GUI_USER_DIR={BUILD}"],
                   cwd=ROOT, check=True)
    subprocess.run(["make", "build", f"CONFIG={config}", f"BUILD_DIR={BUILD}",
                    f"MT6261_BUILD_DIR={BUILD}", f"MT6261_INITRAMFS_LIST={BUILD}/initramfs.list",
                    "JOBS=4"], cwd=ROOT, check=True)


def exercise(case, budget):
    with tempfile.TemporaryDirectory(dir=BUILD) as temp:
        disk = None
        if case != "absent":
            disk = Path(temp) / "sd.img"
            build_ext2_disk(disk)
            if case == "invalid":
                # Keep the partition table intact, invalidate the ext2 superblock.
                with disk.open("r+b") as image:
                    image.seek(64 * 512 + 1024 + 56)
                    image.write(bytes(2))
        before = digest(disk) if disk else None
        guest = run_guest(BUILD, disk, budget, readonly=True, log_prefix="GUI-RUN:",
                          rtc_profile="synthetic-progressing",
                          lcd_ppm_path=BUILD / f"{case}.ppm")
        lcd = guest["lcd_capture"]
        log = "\n".join(guest["guest_lines"])
        if (guest["error"] or CASES[case] not in log or
                "GUI-RUN: exec /bin/lavshell" not in log or
                "USB recovery shell started" not in log or
                "GUI-RUN: COMPLETE" in log or guest["cmd24_count"] or
                (disk and (digest(disk) != before or not guest["cmd17_count"])) or
                not lcd["display_on"] or lcd["pixel_overflow"] or
                lcd["pixel_bytes_written"] < 40960):
            raise RuntimeError(f"{case} failed: {guest}")
        return {"guest": guest, "disk_sha256_before_and_after": before}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", action="store_true")
    parser.add_argument("--instructions", type=int, default=55_000_000)
    parser.add_argument("--case", choices=CASES)
    args = parser.parse_args()
    BUILD.mkdir(parents=True, exist_ok=True)
    if args.build:
        build()
    config = (BUILD / ".config").read_text().splitlines()
    if ("CONFIG_MMC_MT6261_RO=y" not in config or "CONFIG_EXT2_FS=y" not in config or
            any(f"CONFIG_MMC_MT6261_{mode}_RW=y" in config for mode in ("VIRT", "PHYS"))):
        raise RuntimeError("expected read-only MMC and ext2")
    report = {"kernel_sha256": digest(BUILD / "arch/arm/boot/Image"),
              "shell_sha256": digest(BUILD / "lavshell.bflt"),
              "init_sha256": digest(BUILD / "gui_run_init.bflt"),
              "hardware_verified": False, "cases": {}}
    for case in [args.case] if args.case else CASES:
        report["cases"][case] = exercise(case, args.instructions)
        print(f"{case}: PASS", flush=True)
    (BUILD / "fallback.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
