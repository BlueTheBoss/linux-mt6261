#!/usr/bin/env python3
"""Run the ARM bFLT variadic-format probe inside the real Linux guest in LavEmu."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "emulator"))

from lavemu.bus import MsdcController  # noqa: E402
from lavemu.cpu import ArmCpu  # noqa: E402
from lavemu.kernel_probe import ATAGS_BASE, IMAGE_BASE, MACHINE_ID, RAM_END  # noqa: E402
from lavemu.memory import AddressSpace  # noqa: E402
from lavemu.sdcard import VirtualSdCard  # noqa: E402
from lavemu.storage import VirtualSdImage  # noqa: E402
from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2  # noqa: E402


def find_symbol(vmlinux: Path, name: str) -> int:
    symbols = subprocess.check_output(["arm-none-eabi-nm", str(vmlinux)], text=True)
    for line in symbols.splitlines():
        fields = line.split()
        if len(fields) == 3 and fields[2] == name:
            return int(fields[0], 16)
    raise KeyError(f"symbol {name!r} not found in {vmlinux}")


def decode_log(raw: bytes) -> list[str]:
    lines = []
    pos = 0
    while pos + 16 <= len(raw):
        _, rec_len, text_len, dict_len, _, _ = struct.unpack_from("<QHHHBB", raw, pos)
        if not rec_len or rec_len < 16 + text_len + dict_len or pos + rec_len > len(raw):
            break
        lines.append(raw[pos + 16:pos + 16 + text_len].decode("utf-8", errors="replace"))
        pos += rec_len
    return lines


def run(build_dir: Path, sd_path: Path, instructions: int = 80_000_000) -> dict:
    image_path = build_dir / "arch/arm/boot/Image"
    image = image_path.read_bytes()
    log_addr = find_symbol(build_dir / "vmlinux", "__log_buf")
    sd_store = VirtualSdImage(sd_path, readonly=True)
    card = VirtualSdCard(image=sd_store, high_capacity=True)
    msdc = MsdcController(card=card,
                          r2_register_order=MsdcController.VERIFIED_A3_R2_ORDER)
    cpu = ArmCpu(memory=AddressSpace.mt6261(), instructions_per_tick=10_000,
                 msdc_controller=msdc, lcd_panel="lcd-002",
                 execution_profile="accelerated", allow_upll_word_access=True)
    cpu.write(IMAGE_BASE, image)
    cpu.write(ATAGS_BASE, struct.pack(
        "<11I", 5, 0x54410001, 1, 4096, 0,
        4, 0x54410002, RAM_END, 0, 0, 0))
    cpu.set_reg(UC_ARM_REG_CPSR, 0xD3)
    cpu.set_reg(UC_ARM_REG_R0, 0)
    cpu.set_reg(UC_ARM_REG_R1, MACHINE_ID)
    cpu.set_reg(UC_ARM_REG_R2, ATAGS_BASE)

    started = time.monotonic()
    error = None
    try:
        cpu.run(IMAGE_BASE, count=instructions)
    except Exception as exc:  # report emulator boundary with the test result
        error = str(exc)
    finally:
        sd_store.close()
    guest_lines = decode_log(cpu.read(log_addr, 16384))
    lines = [line for line in guest_lines if "LIBC-FMT64:" in line]
    expected_labels = ("signed32", "unsigned32", "signed64", "unsigned64",
                       "mixed", "spilled_mixed")
    checks = {label: any(f"{label} got=[" in line and "expected=[" in line
                         for line in lines) for label in expected_labels}
    passed = (error is None and all(checks.values()) and
              any("LIBC-FMT64: PASS" in line for line in lines) and
              not any("<3>LIBC-FMT64:" in line for line in lines))
    return {
        "schema": "lavos-libc-fmt64-guest-v1",
        "image": str(image_path),
        "image_bytes": len(image),
        "image_sha256": hashlib.sha256(image).hexdigest(),
        "probe_bflt_sha256": hashlib.sha256(
            (build_dir / "libc_fmt64_probe.bflt").read_bytes()).hexdigest(),
        "kernel_config_sha256": hashlib.sha256(
            (build_dir / ".config").read_bytes()).hexdigest(),
        "kernel_baseline": "Linux 3.18.140",
        "instruction_count": cpu.instruction_count,
        "elapsed_seconds_host_only": round(time.monotonic() - started, 3),
        "error": error,
        "msdc_command_count": sum(e.get("action") == "command" for e in msdc.events),
        "probe_lines": lines,
        "checks": checks,
        "passed": passed,
        "hardware_verified": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build_dir", type=Path)
    parser.add_argument("sd_image", type=Path)
    parser.add_argument("--instructions", type=int, default=80_000_000)
    parser.add_argument("--result", type=Path)
    args = parser.parse_args()
    report = run(args.build_dir.resolve(), args.sd_image.resolve(), args.instructions)
    if args.result:
        args.result.parent.mkdir(parents=True, exist_ok=True)
        args.result.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
