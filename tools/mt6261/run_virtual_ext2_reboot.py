#!/usr/bin/env python3
"""Build and verify native Linux ext2 persistence across two LavEmu boots.

All writes target a disposable virtual SD image under the selected build
directory. The second Linux guest boot reuses the same image and verifies the
first boot's file updates and removals. No physical block device is opened.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "emulator"))

from lavemu.bus import MsdcController  # noqa: E402
from lavemu.bus import ScriptedUsbDevice  # noqa: E402
from lavemu.cpu import ArmCpu, CpuFault  # noqa: E402
from lavemu.memory import AddressSpace  # noqa: E402
from lavemu.sdcard import VirtualSdCard  # noqa: E402
from lavemu.storage import VirtualSdImage  # noqa: E402
from lavemu.kernel_probe import ATAGS_BASE, IMAGE_BASE, MACHINE_ID, RAM_END  # noqa: E402
from unicorn.arm_const import (  # noqa: E402
    UC_ARM_REG_CPSR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
)


def find_symbol(vmlinux: Path, wanted: str) -> int:
    output = subprocess.check_output(["arm-none-eabi-nm", str(vmlinux)], text=True)
    for line in output.splitlines():
        fields = line.split()
        if len(fields) == 3 and fields[2] == wanted:
            return int(fields[0], 16)
    raise KeyError(f"symbol {wanted!r} not found in {vmlinux}")


def decode_printk_log(raw: bytes) -> list[str]:
    """Decode complete Linux 3.18 printk records from a linearized log ring."""
    lines = []
    pos = 0
    while pos + 16 <= len(raw):
        _, rec_len, text_len, _, _, _ = struct.unpack_from("<QHHHBB", raw, pos)
        if rec_len == 0 or pos + rec_len > len(raw):
            break
        lines.append(raw[pos + 16:pos + 16 + text_len].decode("utf-8", errors="replace"))
        pos += rec_len
    return lines


def run_guest(build_dir: Path, disk: Path | None, instruction_budget: int,
              readonly: bool, log_prefix: str = "EXT2-RW-3D:",
              keypad_script: str | None = None,
              rtc_profile: str | None = None,
              lcd_ppm_path: Path | None = None,
              keypad_after_gui_exec: bool = False) -> dict:
    image_path = build_dir / "arch/arm/boot/Image"
    vmlinux = build_dir / "vmlinux"
    log_addr = find_symbol(vmlinux, "__log_buf")
    log_first_addr = find_symbol(vmlinux, "log_first_idx")
    log_next_addr = find_symbol(vmlinux, "log_next_idx")
    log_size = 1 << 14
    if disk is None and not readonly:
        raise ValueError("absent card requires read-only mode")
    store = VirtualSdImage(disk, readonly=readonly) if disk is not None else None
    card = VirtualSdCard(image=store, high_capacity=True, present=store is not None)
    msdc = MsdcController(
        card=card,
        r2_register_order=MsdcController.VERIFIED_A3_R2_ORDER,
        allow_cmd24_write=not readonly,
    )
    cpu = ArmCpu(
        memory=AddressSpace.mt6261(),
        instructions_per_tick=10_000,
        msdc_controller=msdc,
        lcd_panel="lcd-002",
        execution_profile="accelerated",
        allow_upll_word_access=True,
        rtc_profile=rtc_profile,
    )
    injected_keys = []
    key_name_to_code = {
        "F1": 59, "SOFT_LEFT": 59, "F2": 60, "SOFT_RIGHT": 60,
        "BACK": 60, "UP": 103, "DOWN": 108, "LEFT": 105,
        "RIGHT": 106, "OK": 352, "ENTER": 352, "SEND": 231,
        "0": 11, "1": 2, "2": 3, "3": 4, "4": 5, "5": 6,
        "6": 7, "7": 8, "8": 9, "9": 10, "STAR": 55, "HASH": 523,
    }
    def schedule_keys(base_instruction: int) -> None:
        if not keypad_script:
            return
        matrix = {code: (word, bit) for word, bit, code in
                  ScriptedUsbDevice.KEYPAD_SCRIPT}
        for spec in keypad_script.split(","):
            name, sep, timing = spec.strip().upper().partition("@")
            if not sep or name not in key_name_to_code:
                raise ValueError("invalid keypad item %r; expected KEY@INSN[:HOLD]" % spec)
            at_text, sep, hold_text = timing.partition(":")
            at_insn = int(at_text, 0)
            hold_insn = int(hold_text, 0) if sep else 300_000
            if at_insn < 0 or hold_insn <= 0:
                raise ValueError("keypad instruction and hold values must be positive")
            code = key_name_to_code[name]
            if code not in matrix:
                raise ValueError("key %s has no verified virtual matrix mapping" % name)
            word, bit = matrix[code]
            absolute_insn = base_instruction + at_insn
            cpu.keypad.schedule_key(word, bit, True, absolute_insn)
            cpu.keypad.schedule_key(word, bit, False, absolute_insn + hold_insn)
            injected_keys.append({"key": name, "instruction": at_insn,
                                  "absolute_instruction": absolute_insn,
                                  "hold_instructions": hold_insn})
    if keypad_script and not keypad_after_gui_exec:
        schedule_keys(0)
    if keypad_after_gui_exec and not keypad_script:
        raise ValueError("keypad_after_gui_exec requires a keypad_script")
    image = image_path.read_bytes()
    cpu.write(IMAGE_BASE, image)
    tags = (5, 0x54410001, 1, 4096, 0, 4, 0x54410002, RAM_END, 0, 0, 0)
    cpu.write(ATAGS_BASE, struct.pack("<11I", *tags))
    cpu.set_reg(UC_ARM_REG_CPSR, 0xD3)
    cpu.set_reg(UC_ARM_REG_R0, 0)
    cpu.set_reg(UC_ARM_REG_R1, MACHINE_ID)
    cpu.set_reg(UC_ARM_REG_R2, ATAGS_BASE)

    started = time.monotonic()
    error = None
    try:
        if keypad_after_gui_exec:
            remaining = instruction_budget
            trigger = b"GUI-RUN: exec /bin/lavshell"
            scheduled = False
            while remaining > 0:
                chunk = min(1_000_000, remaining)
                cpu.run(cpu.reg(UC_ARM_REG_PC) if cpu.instruction_count else IMAGE_BASE,
                        count=chunk)
                remaining -= chunk
                if trigger in cpu.read(log_addr, log_size):
                    schedule_keys(cpu.instruction_count)
                    scheduled = True
                    break
            if not scheduled:
                raise CpuFault("GUI exec marker not observed before keypad schedule budget")
            if remaining > 0:
                cpu.run(cpu.reg(UC_ARM_REG_PC), count=remaining)
        else:
            cpu.run(IMAGE_BASE, count=instruction_budget)
    except CpuFault as exc:
        error = str(exc)
    finally:
        if store is not None:
            store.close()
    elapsed = time.monotonic() - started
    raw_log = cpu.read(log_addr, log_size)
    first_idx = struct.unpack("<I", cpu.read(log_first_addr, 4))[0]
    next_idx = struct.unpack("<I", cpu.read(log_next_addr, 4))[0]
    if first_idx >= log_size or next_idx >= log_size:
        logs = []
    else:
        linear_log = (raw_log[first_idx:next_idx] if first_idx <= next_idx else
                      raw_log[first_idx:] + raw_log[:next_idx])
        logs = decode_printk_log(linear_log)
    lcd_capture = None
    if lcd_ppm_path is not None:
        lcd_device = next((device for device in cpu.mmio.devices
                           if device.__class__.__name__ == "VirtualLcdPanel"), None)
        if lcd_device is None:
            raise RuntimeError("LCD capture requested but no virtual LCD device is enabled")
        ppm = lcd_device.ppm_bytes()
        lcd_ppm_path.parent.mkdir(parents=True, exist_ok=True)
        lcd_ppm_path.write_bytes(ppm)
        lcd_capture = {
            "path": str(lcd_ppm_path),
            "bytes": len(ppm),
            "sha256": hashlib.sha256(ppm).hexdigest(),
            "format": "P6 RGB888 converted from captured RGB565",
            "pixel_bytes_written": lcd_device.pixel_bytes_written,
            "pixel_overflow": lcd_device.pixel_overflow,
            "display_on": lcd_device.display_on,
        }
    commands = [event.get("opcode") for event in msdc.events
                if event.get("action") == "command"]
    return {
        "instruction_budget": instruction_budget,
        "instruction_count": cpu.instruction_count,
        "elapsed_seconds_host_only": round(elapsed, 3),
        "error": error,
        "trace_checkpoint_code": struct.unpack("<I", cpu.read(0x3008, 4))[0],
        "trace_checkpoint_name": {
            13: "init execution attempt",
            15: "normal idle entry",
        }.get(struct.unpack("<I", cpu.read(0x3008, 4))[0], "other"),
        "guest_lines": [line for line in logs if log_prefix in line],
        "cmd17_count": commands.count(17),
        "cmd24_count": commands.count(24),
        "keypad_script": injected_keys,
        "lcd_capture": lcd_capture,
        "hardware_verified": False,
    }


def host_oracle(disk: Path, output_dir: Path) -> dict:
    part_offset = 64 * 512
    partition = output_dir / "host-oracle.ext2"
    partition.write_bytes(disk.read_bytes()[part_offset:])
    check = subprocess.run(
        ["e2fsck", "-fn", str(partition)], capture_output=True, text=True,
    )
    if check.returncode != 0:
        raise RuntimeError(f"e2fsck failed ({check.returncode}): {check.stdout}\n{check.stderr}")
    files = {}
    for name, expected in (
        ("hello.txt", b"lavos-ext2-modified-ok\n"),
        ("renamed.txt", b"lavos-ext2-write-ok\n"),
        ("sub/nested.txt", b"lavos-nested-ok\n"),
    ):
        result = subprocess.run(
            ["debugfs", "-R", f"cat /{name}", str(partition)],
            capture_output=True,
        )
        if result.returncode != 0 or result.stdout != expected:
            raise RuntimeError(f"debugfs readback mismatch for /{name}")
        files[name] = hashlib.sha256(result.stdout).hexdigest()
    listing = subprocess.run(
        ["debugfs", "-R", "ls -p /", str(partition)],
        capture_output=True, text=True, check=True,
    ).stdout
    if "/keep.bin" in listing or "/created.txt" in listing:
        raise RuntimeError("debugfs root listing contains a file expected to be absent")
    return {
        "e2fsck_returncode": check.returncode,
        "e2fsck_summary": check.stdout.splitlines()[-1] if check.stdout.splitlines() else "",
        "verified_file_sha256": files,
        "removed_files_absent": True,
        "partition_sha256": hashlib.sha256(partition.read_bytes()).hexdigest(),
    }


def build(build_dir: Path, jobs: int) -> None:
    probe = build_dir / "ext2_rw_probe.bflt"
    initramfs = build_dir / "initramfs.list"
    env = os.environ.copy()
    env["CROSS_COMPILE"] = "arm-none-eabi-"
    env["LAVOS_SYSROOT"] = str(ROOT / "build/toolchain-nommu/sysroot")
    subprocess.run([
        str(ROOT / "tools/mt6261/toolchain/lavos-cc"), "-s", "16384",
        "-o", str(probe), str(ROOT / "tools/mt6261/userspace/ext2_rw_probe.c"),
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


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-dir", type=Path,
                        default=ROOT / "build/out/virt-sd-reboot")
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--instructions", type=int, default=65_000_000)
    parser.add_argument("--result", type=Path)
    args = parser.parse_args(argv)
    if args.jobs < 1 or args.instructions < 1:
        parser.error("--jobs and --instructions must be positive")
    build_dir = args.build_dir.resolve()
    build_dir.mkdir(parents=True, exist_ok=True)
    disk = build_dir / "disposable-sd.ext2.img"
    fixture = ROOT / "tools/mt6261/build_ext2_fixture.py"
    subprocess.run([
        sys.executable, str(fixture), str(disk), "--total-sectors", "4096",
        "--manifest", str(build_dir / "disposable-sd.manifest.json"),
    ], cwd=ROOT, check=True, capture_output=True, text=True)
    build(build_dir, args.jobs)

    first = run_guest(build_dir, disk, args.instructions, readonly=False)
    if first["error"] is not None or not any(
            "EXT2-RW-3D: PASS" in line for line in first["guest_lines"]):
        raise RuntimeError(f"first guest boot failed: {first}")
    second = run_guest(build_dir, disk, args.instructions, readonly=False)
    if second["error"] is not None or not any(
            "second cold boot persisted files and unlink OK" in line
            for line in second["guest_lines"]):
        raise RuntimeError(f"second guest boot did not verify persistence: {second}")

    oracle = host_oracle(disk, build_dir)
    image = build_dir / "arch/arm/boot/Image"
    report = {
        "schema": "lavos-virtual-ext2-second-boot-v1",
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
        "host_oracle": oracle,
        "hardware_verified": False,
    }
    out = args.result or (build_dir / "second-boot-persistence.json")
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
        "host_oracle": oracle,
        "hardware_verified": False,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
