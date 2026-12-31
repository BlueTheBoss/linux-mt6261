#!/usr/bin/env python3
"""Run LavOS GUI storage shutdown acceptance on a disposable virtual SD.

The runner rebuilds the test-only initramfs and the kernel that embeds it,
boots a native Linux guest in LavEmu, then requires PID 1 timer markers and a
clean host ext2 check. It never opens a physical block device.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/mt6261"))
from run_virtual_ext2_reboot import run_guest  # noqa: E402


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def command(args: list[str]) -> None:
    subprocess.run(args, cwd=ROOT, check=True)


def debugfs_cat(partition: Path, path: str) -> bytes:
    result = subprocess.run(["debugfs", "-R", f"cat {path}", str(partition)],
                            capture_output=True)
    if result.returncode != 0:
        raise RuntimeError(f"debugfs could not read {path}: {result.stderr!r}")
    return result.stdout


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-dir", type=Path,
                        default=ROOT / "build/out/gui-virt-sd-rw")
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--instructions", type=int, default=165_000_000)
    parser.add_argument("--keypad-script",
                        help="optional KEY@INSN[:HOLD],... virtual keypad schedule")
    parser.add_argument("--keypad-after-gui-exec", action="store_true",
                        help="interpret keypad instruction values relative to GUI exec log")
    parser.add_argument("--require-settings", action="store_true",
                        help="fail unless /lavos/settings.kv exists on the virtual SD")
    parser.add_argument("--require-note", action="store_true",
                        help="fail unless /lavos/notes/1.txt exists on the virtual SD")
    parser.add_argument("--verify-reboot", action="store_true",
                        help="boot the same virtual SD again and verify requested files")
    parser.add_argument("--result", type=Path)
    args = parser.parse_args(argv)
    if args.jobs < 1 or args.instructions < 1:
        parser.error("--jobs and --instructions must be positive")

    build_dir = args.build_dir.resolve()
    build_dir.mkdir(parents=True, exist_ok=True)
    user_dir = build_dir
    required = [user_dir / name for name in
                ("lavshell.bflt", "lavsh.bflt", "busybox.bflt", "lavtime.bflt")]
    missing = [str(path) for path in required if not path.is_file()]
    if missing:
        raise RuntimeError("build current GUI user artifacts first; missing: " +
                           ", ".join(missing))

    init = user_dir / "gui_run_init.bflt"
    env = os.environ.copy()
    env["CROSS_COMPILE"] = "arm-none-eabi-"
    env["LAVOS_SYSROOT"] = str(ROOT / "build/toolchain-nommu/sysroot")
    subprocess.run([
        str(ROOT / "tools/mt6261/toolchain/lavos-cc"), "-s", "16384",
        "-DLAVOS_VIRT_SD_RW_ACCEPTANCE",
        "-DLAVOS_VIRT_SD_RW_TIMER_DIAGNOSTIC",
        "-o", str(init), str(ROOT / "tools/mt6261/userspace/gui_run_init.c"),
    ], cwd=ROOT, env=env, check=True)
    command([
        sys.executable, str(ROOT / "tools/mt6261/userspace/build_gui_initramfs.py"),
        "--output", str(user_dir), "--init", str(init),
        "--lavshell", str(user_dir / "lavshell.bflt"),
        "--lavsh", str(user_dir / "lavsh.bflt"),
        "--busybox", str(user_dir / "busybox.bflt"),
        "--timing", str(user_dir / "lavtime.bflt"),
    ])
    command([
        "make", "build", f"CONFIG={ROOT / 'configs/mt6261_lavos_gui_virt_sd_rw_defconfig'}",
        f"BUILD_DIR={build_dir}", f"MT6261_BUILD_DIR={build_dir}",
        f"MT6261_INITRAMFS_LIST={user_dir / 'initramfs.list'}",
        f"JOBS={args.jobs}",
    ])

    disk = build_dir / "disposable-sd.ext2.img"
    command([
        sys.executable, str(ROOT / "tools/mt6261/build_ext2_fixture.py"),
        "--label", "LAVOS_GUI_RW", "--total-sectors", "4096", str(disk),
    ])
    kernel = build_dir / "arch/arm/boot/Image"
    guest = run_guest(build_dir, disk, args.instructions, readonly=False,
                      log_prefix="GUI-RUN:", keypad_script=args.keypad_script,
                      rtc_profile="synthetic-progressing",
                      keypad_after_gui_exec=args.keypad_after_gui_exec)
    if guest["error"] is not None:
        raise RuntimeError(f"native guest emulator fault: {guest['error']}")

    partition = build_dir / "gui-storage-host-oracle.ext2"
    partition.write_bytes(disk.read_bytes()[64 * 512:])
    marker_exec = debugfs_cat(partition, "/.lavos-gui-after-exec")
    marker_timer = debugfs_cat(partition, "/.lavos-gui-timer-wait")
    check = subprocess.run(["e2fsck", "-fn", str(partition)],
                           capture_output=True, text=True)
    if marker_exec != b"GUI child exec returned to PID 1\n":
        raise RuntimeError(f"GUI exec marker mismatch: {marker_exec!r}")
    match = re.search(rb"elapsed_ms=(\d+)", marker_timer)
    if not match or not 45_000 <= int(match.group(1)) <= 60_000:
        raise RuntimeError(f"guest monotonic timer marker invalid: {marker_timer!r}")
    if check.returncode != 0 or "Fix? no" in check.stdout or "still has errors" in check.stdout:
        raise RuntimeError(f"ext2 is not clean after guest shutdown:\n{check.stdout}\n{check.stderr}")

    settings = debugfs_cat(partition, "/lavos/settings.kv")
    if args.require_settings and not settings:
        raise RuntimeError("GUI keypad workload did not create /lavos/settings.kv")
    note = debugfs_cat(partition, "/lavos/notes/1.txt")
    if args.require_note and not note:
        raise RuntimeError("GUI keypad workload did not create /lavos/notes/1.txt")
    reboot = None
    if args.verify_reboot:
        second_guest = run_guest(
            build_dir, disk, args.instructions, readonly=False,
            log_prefix="GUI-RUN:", rtc_profile="synthetic-progressing",
        )
        if second_guest["error"] is not None:
            raise RuntimeError(f"second native guest emulator fault: {second_guest['error']}")
        second_partition = build_dir / "gui-storage-second-boot.ext2"
        second_partition.write_bytes(disk.read_bytes()[64 * 512:])
        second_check = subprocess.run(["e2fsck", "-fn", str(second_partition)],
                                      capture_output=True, text=True)
        second_settings = debugfs_cat(second_partition, "/lavos/settings.kv")
        second_note = debugfs_cat(second_partition, "/lavos/notes/1.txt")
        if args.require_settings and second_settings != settings:
            raise RuntimeError("settings readback differs after second native boot")
        if args.require_note and second_note != note:
            raise RuntimeError("Notes readback differs after second native boot")
        if second_check.returncode != 0:
            raise RuntimeError(
                f"ext2 is not clean after second guest boot:\n"
                f"{second_check.stdout}\n{second_check.stderr}"
            )
        reboot = {
            "guest": second_guest,
            "settings_sha256": hashlib.sha256(second_settings).hexdigest()
            if second_settings else None,
            "note_sha256": hashlib.sha256(second_note).hexdigest()
            if second_note else None,
            "e2fsck_exit_code": second_check.returncode,
            "e2fsck_summary": (second_check.stdout.splitlines()[-1]
                               if second_check.stdout.splitlines() else ""),
        }
    report = {
        "schema": "lavos-gui-virtual-storage-shutdown-v1",
        "source_revision": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "physical_writes": False,
        "hardware_verified": False,
        "build": {
            "config": "configs/mt6261_lavos_gui_virt_sd_rw_defconfig",
            "kernel_bytes": kernel.stat().st_size,
            "kernel_sha256": digest(kernel),
            "init_bytes": init.stat().st_size,
            "init_sha256": digest(init),
        },
        "guest": guest,
        "markers": {
            "after_exec": marker_exec.decode("ascii"),
            "timer_wait": marker_timer.decode("ascii"),
        },
        "settings_file": {
            "present": bool(settings),
            "content": settings.decode("ascii", errors="replace"),
            "sha256": hashlib.sha256(settings).hexdigest() if settings else None,
        },
        "note_file": {
            "path": "/lavos/notes/1.txt",
            "present": bool(note),
            "content": note.decode("ascii", errors="replace"),
            "sha256": hashlib.sha256(note).hexdigest() if note else None,
        },
        "clean_reboot": reboot,
        "virtual_disk_sha256": digest(disk),
        "e2fsck": {
            "command": "e2fsck -fn",
            "exit_code": check.returncode,
            "summary": check.stdout.splitlines()[-1] if check.stdout.splitlines() else "",
            "output": check.stdout,
        },
        "acceptance": "PASS_GUEST_SYNC_UNMOUNT_AND_EXT2_CHECK",
    }
    output = args.result or build_dir / "gui-storage-shutdown.json"
    output = output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "report": str(output),
        "kernel_sha256": report["build"]["kernel_sha256"],
        "virtual_disk_sha256": report["virtual_disk_sha256"],
        "settings_present": report["settings_file"]["present"],
        "note_present": report["note_file"]["present"],
        "reboot_verified": reboot is not None,
        "e2fsck_exit_code": check.returncode,
        "hardware_verified": False,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
