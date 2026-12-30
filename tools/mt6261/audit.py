#!/usr/bin/env python3
"""Audit an MT6261 raw Image and prepare a RAM-only staging package."""
from hashlib import sha256
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile
import zlib

CROSS = os.environ.get("CROSS_COMPILE", "arm-none-eabi-")
IMAGE_BASE = 0x8000
STAGING = 0x200000
RAM_END = 0x3FB000
STAGE_BASE = 0x70008800
STAGE_STATUS = 0x7000A800
PACKAGE_MAGIC = 0x4C415649


def run(tool, *args):
    return subprocess.check_output([CROSS + tool, *args], text=True)


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def symbols(elf):
    pairs = (line.split(maxsplit=2) for line in run("nm", "-n", elf).splitlines())
    return {
        parts[2]: int(parts[0], 16)
        for parts in pairs
        if len(parts) == 3 and re.fullmatch(r"[0-9a-fA-F]+", parts[0])
    }


def audit_elf(elf, disassembly):
    header = run("readelf", "-h", "-A", elf)
    require(re.search(r"^\s*Machine:\s+ARM\s*$", header, re.M), f"{elf}: expected ARM ELF")
    require("little endian" in header and "soft-float ABI" in header,
            f"{elf}: expected little endian and soft-float ABI")
    require(re.search(r"Tag_CPU_arch: v5TEJ?$", header, re.M), f"{elf}: expected ARMv5TE/TEJ")
    require(not re.search(r"Tag_(?:FP_arch|Advanced_SIMD_arch)|Thumb-2", header),
            f"{elf}: unexpected FPU, SIMD or Thumb-2 attributes")

    listing = run("objdump", "-d", elf)
    disassembly.write_text(listing)
    instructions = re.findall(r"^\s*[\da-f]+:\s+[\da-f]{4,8}(?: [\da-f]{4})?\s+([a-z][a-z0-9.]*)\b",
                              listing, re.M)
    forbidden = re.compile(
        r"^(?:mcr|mrc|cdp|ldc|stc|dmb|dsb|isb|ldrex|strex|clrex|cps|setend|srs|rfe|"
        r"movw|movt|rev|[us]xt|[us]at|wfi|wfe|sev|udiv|sdiv|bkpt|v(?:mov|ldr|str|push|pop))"
    )
    require(instructions and not any(forbidden.match(op) for op in instructions),
            f"{elf}: review unexpected instructions in {disassembly}")
    require(not run("nm", "-u", elf).strip(), f"{elf}: unresolved symbols")
    return header


def main():
    out = Path(sys.argv[1])
    handoff = out / "handoff"
    handoff.mkdir(parents=True, exist_ok=True)
    elf = out / "vmlinux"
    stage = handoff / "stage.elf"
    stage_bin = handoff / "stage.bin"
    image = out / "arch/arm/boot/Image"
    package = handoff / "staged-image.bin"
    package.unlink(missing_ok=True)
    for required in (out / ".config", out / "vmlinux", image, stage):
        require(required.is_file(), f"missing audit input: {required}")
    config = set((out / ".config").read_text().splitlines())
    require({"CONFIG_ARCH_MT6261=y", "CONFIG_CPU_ARM7EJS=y", "CONFIG_AEABI=y",
             "# CONFIG_MMU is not set", "CONFIG_DRAM_SIZE=0x003fb000"} <= config,
            "unexpected MT6261 config")
    for option in ("CPU_CP15", "CPU_ARM7TDMI", "ARCH_AT91", "SMP",
                   "ARM_DMA_MEM_BUFFERABLE", "XIP_KERNEL", "THUMB2_KERNEL"):
        require(f"CONFIG_{option}=y" not in config, f"unexpected config: {option}")

    report = audit_elf(elf, handoff / "vmlinux.dis")
    report += run("readelf", "-W", "-l", "-S", elf)
    report += audit_elf(stage, handoff / "stage.dis")
    (handoff / "elf-layout.txt").write_text(report)
    sym = symbols(elf)
    stage_sym = symbols(stage)
    require(sym["stext"] == sym["_text"] == IMAGE_BASE, "raw Image entry mismatch")
    require(".head.text" in report and ".vectors" in report and ".stubs" in report,
            "missing boot sections")
    require(re.search(r"\.vectors\s+PROGBITS\s+00000000", report) and
            re.search(r"\.stubs\s+PROGBITS\s+00001000", report),
            "unexpected vectors or stubs VMA")
    for name in ("start_kernel", "__mmap_switched", "__arm7ejs_proc_info",
                 "__mach_desc_MT6261",
                 "mt6261_kernel_entry_led_checkpoint",
                 "mt6261_start_kernel_led_checkpoint"):
        require(name in sym, f"missing kernel symbol: {name}")
    require("mt6261_boot_checkpoint" in sym,
            "missing multi-stage MT6261 startup diagnostic")
    if "CONFIG_MT6261_IRQ_GATE=y" in config:
        require("mt6261_irq_gate" in sym, "missing diagnostic IRQ gate")
    elif "mt6261_init_cirq" in sym:
        for name in ("mt6261_handle_irq", "mt6261_init_time", "gpt_interrupt"):
            require(name in sym, f"missing core bring-up symbol: {name}")
        lavboot_console = "CONFIG_MT6261_LAVBOOT_CONSOLE=y" in config
        require(("mt6261_lavboot_console_init" in sym) == lavboot_console,
                "LavBoot console initcall does not match configuration")
        if lavboot_console:
            require("mt6261_lcd_console_init" not in sym,
                    "IRQ-gate LCD console linked into LavBoot image")
        else:
            require("mt6261_lcd_console_init" not in sym,
                    "early LCD console linked into core image")
        lcd_diag = "CONFIG_MT6261_LCD_DIAG=y" in config
        lcd_pattern = "CONFIG_MT6261_LCD_PATTERN=y" in config
        require(("mt6261_lcd_diag" in sym) == lcd_diag,
                "LCD diagnostic symbol does not match configuration")
        require(("font_6x10" in sym) == (lcd_pattern or lavboot_console) and
                ("lcd_write_pattern" in sym) == lcd_pattern,
                "LCD pattern code or font does not match configuration")
    else:
        require("mt6261_irq_gate" in sym, "missing platform IRQ implementation")
    require(not any(name.startswith(("at91", "__mach_desc_AT91")) for name in sym),
            "AT91 symbol present")
    require(stage_sym["_start"] == STAGE_BASE and stage_sym["__stage_status"] == STAGE_STATUS
            and stage_sym["__stage_end"] <= STAGE_STATUS, "invalid SYSRAM stage layout")
    data = image.read_bytes()
    require(4 <= len(data) <= sym["_end"] - IMAGE_BASE <= STAGING - IMAGE_BASE,
            "kernel BSS or raw payload overlaps the staging range")
    require(len(data) + 16 <= RAM_END - STAGING, "staging package exceeds PSRAM window")
    require(0 < stage_bin.stat().st_size <= STAGE_STATUS - STAGE_BASE, "stage size exceeds SYSRAM")
    with tempfile.TemporaryDirectory() as tmp:
        expected = Path(tmp) / "Image"
        run("objcopy", "-O", "binary", "-R", ".comment", "-S", elf, expected)
        require(expected.read_bytes() == data, "raw Image does not match kernel ELF")
    crc = zlib.crc32(data)
    package.write_bytes(struct.pack("<4I", PACKAGE_MAGIC, len(data), sym["_end"], crc) + data)
    size = run("size", elf, stage)
    metrics = [size.rstrip(), f"Kernel entry: {IMAGE_BASE:#010x}",
               f"start_kernel: {sym['start_kernel']:#010x}",
               f"Kernel resident end: {sym['_end']:#010x}",
               f"Kernel linked RAM span: {sym['_end'] - IMAGE_BASE} bytes"]
    for artifact in image, stage_bin, package:
        content = artifact.read_bytes()
        metrics.append(f"{artifact.name}: {len(content)} bytes, SHA-256 {sha256(content).hexdigest()}")
    metrics.append(f"Staged payload CRC32: {crc:08x}")
    result = "\n".join(metrics) + "\n"
    (handoff / "sizes.txt").write_text(result)
    print(result, end="")


if __name__ == "__main__":
    main()
