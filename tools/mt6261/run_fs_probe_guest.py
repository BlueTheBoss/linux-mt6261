#!/usr/bin/env python3
"""Boot a Stage 3A fs_probe Image in LavEmu and print decoded Linux __log_buf lines."""

import argparse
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


def find_symbol(vmlinux: Path, symbol: str) -> int:
    out = subprocess.check_output(["arm-none-eabi-nm", str(vmlinux)], text=True)
    for line in out.splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[2] == symbol:
            return int(parts[0], 16)
    raise KeyError(f"symbol {symbol!r} not found in {vmlinux}")


def decode_printk_log(raw: bytes):
    """Decode Linux 3.18 struct printk_log records from __log_buf."""
    lines = []
    pos = 0
    while pos + 16 <= len(raw):
        ts_nsec, rec_len, text_len, dict_len, facility, flags_level = struct.unpack_from(
            "<QHHHBB", raw, pos
        )
        if rec_len == 0:
            break
        if pos + rec_len > len(raw):
            break
        text = raw[pos + 16:pos + 16 + text_len].decode("utf-8", errors="replace")
        level = flags_level & 0x7
        lines.append((round(ts_nsec / 1e9, 3), level, text))
        pos += rec_len
    return lines


def run_probe(build_dir: Path, sd_image: Path, max_instructions: int = 80_000_000,
              result_out: Path = None) -> dict:
    image_path = build_dir / "arch/arm/boot/Image"
    vmlinux = build_dir / "vmlinux"
    log_buf_addr = find_symbol(vmlinux, "__log_buf")
    log_buf_size = 16384  # CONFIG_LOG_BUF_SHIFT=14

    image = image_path.read_bytes()
    sd_store = VirtualSdImage(sd_image, readonly=True)
    card = VirtualSdCard(image=sd_store, high_capacity=True)
    msdc = MsdcController(card=card, r2_register_order=MsdcController.VERIFIED_A3_R2_ORDER)
    memory = AddressSpace.mt6261()
    cpu = ArmCpu(
        memory=memory,
        instructions_per_tick=10000,
        msdc_controller=msdc,
        lcd_panel="lcd-002",
        execution_profile="accelerated",
        allow_upll_word_access=True,
    )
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
        cpu.run(IMAGE_BASE, count=max_instructions)
    except Exception as exc:  # noqa: BLE001
        error = str(exc)
    elapsed = time.monotonic() - started

    raw_log = cpu.read(log_buf_addr, log_buf_size)
    records = decode_printk_log(raw_log)
    probe_lines = [text for _, _, text in records if "FS-PROBE-3A" in text or "MemTotal:" in text or "MemFree:" in text or "MemAvailable:" in text or "mmcblk0" in text or "mmc0:" in text]
    passed = any("FS-PROBE-3A: PASS" in text for _, _, text in records)

    report = {
        "schema": "lavos-stage3a-fs-probe-v1",
        "build_dir": str(build_dir),
        "sd_image": str(sd_image),
        "elapsed_seconds_host_only": round(elapsed, 3),
        "instruction_count": cpu.instruction_count,
        "error": error,
        "msdc_commands": [(e["opcode"], e.get("argument")) for e in msdc.events if e.get("action") == "command"],
        "probe_lines": probe_lines,
        "total_log_records": len(records),
        "passed": passed and error is None,
        "hardware_verified": False,
    }
    if result_out is not None:
        result_out.parent.mkdir(parents=True, exist_ok=True)
        result_out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build_dir", type=Path)
    parser.add_argument("sd_image", type=Path)
    parser.add_argument("--instructions", type=int, default=80_000_000)
    parser.add_argument("--result", type=Path)
    args = parser.parse_args()
    report = run_probe(args.build_dir, args.sd_image, args.instructions, args.result)
    print(f"elapsed={report['elapsed_seconds_host_only']}s insts={report['instruction_count']} error={report['error']} passed={report['passed']}")
    for line in report["probe_lines"]:
        print(" ", line)
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
