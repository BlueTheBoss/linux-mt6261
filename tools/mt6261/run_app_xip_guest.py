#!/usr/bin/env python3
"""Run the real app-XIP Linux image against disposable virtual NOR in LavEmu."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "emulator"))

from lavemu.cpu import ArmCpu  # noqa: E402
from lavemu.kernel_probe import ATAGS_BASE, IMAGE_BASE, MACHINE_ID, RAM_END  # noqa: E402
from lavemu.memory import AddressSpace  # noqa: E402
from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_R0, UC_ARM_REG_R1  # noqa: E402
from unicorn.arm_const import UC_ARM_REG_R2, UC_ARM_REG_PC  # noqa: E402

LOG_SIZE_DEFAULT = 16 * 1024


def find_symbol(vmlinux: Path, symbol: str) -> int:
    output = subprocess.check_output(["arm-none-eabi-nm", str(vmlinux)], text=True)
    for line in output.splitlines():
        fields = line.split()
        if len(fields) == 3 and fields[2] == symbol:
            return int(fields[0], 16)
    raise KeyError("symbol not found: " + symbol)


def _ring_records(raw: bytes, first: int, next_index: int) -> list[str]:
    texts = []
    pos = first
    seen = 0
    while pos != next_index and seen < len(raw) * 2:
        seen += 1
        if pos + 16 > len(raw):
            pos = 0
            continue
        _ts, record_len, text_len, dict_len, _facility, _flags = struct.unpack_from(
            "<QHHHBB", raw, pos)
        if record_len == 0:
            pos = 0
            continue
        if (record_len < 16 + text_len + dict_len or
                pos + record_len > len(raw)):
            break
        texts.append(raw[pos + 16:pos + 16 + text_len].decode(
            "utf-8", errors="replace"))
        pos = (pos + record_len) % len(raw)
    return texts


def decode_log(vmlinux: Path, cpu: ArmCpu) -> list[str]:
    log_address = find_symbol(vmlinux, "__log_buf")
    first_address = find_symbol(vmlinux, "log_first_idx")
    next_address = find_symbol(vmlinux, "log_next_idx")
    size_address = find_symbol(vmlinux, "log_buf_len")
    size = struct.unpack("<I", cpu.read(size_address, 4))[0]
    if size <= 0 or size > 1024 * 1024:
        size = LOG_SIZE_DEFAULT
    first = struct.unpack("<I", cpu.read(first_address, 4))[0]
    next_index = struct.unpack("<I", cpu.read(next_address, 4))[0]
    return _ring_records(cpu.read(log_address, size), first, next_index)


def run(build_dir: Path, nor_path: Path, manifest_path: Path,
        instruction_budget: int, expect_busybox_pipeline: bool = False) -> dict:
    build_dir = build_dir.resolve()
    image_path = build_dir / "arch/arm/boot/Image"
    vmlinux = build_dir / "vmlinux"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    image = image_path.read_bytes()
    if not image:
        raise ValueError("acceptance Image is empty")
    memory = AddressSpace.mt6261(nor_image=nor_path)
    cpu = ArmCpu(memory=memory, instructions_per_tick=10000,
                 execution_profile="accelerated", msdc_controller=None,
                 allow_upll_word_access=False)
    cpu.write(IMAGE_BASE, image)
    tags = (5, 0x54410001, 1, 4096, 0,
            4, 0x54410002, RAM_END, 0,
            0, 0)
    cpu.write(ATAGS_BASE, struct.pack("<11I", *tags))
    cpu.set_reg(UC_ARM_REG_CPSR, 0xD3)
    cpu.set_reg(UC_ARM_REG_R0, 0)
    cpu.set_reg(UC_ARM_REG_R1, MACHINE_ID)
    cpu.set_reg(UC_ARM_REG_R2, ATAGS_BASE)

    started = time.monotonic()
    error = None
    try:
        cpu.run(IMAGE_BASE, count=instruction_budget)
    except Exception as exc:  # LavEmu reports unsupported guest boundaries here.
        error = str(exc)
    elapsed = time.monotonic() - started
    lines = decode_log(vmlinux, cpu)
    relevant = [line for line in lines if (
        "APP-XIP" in line or "physmap" in line or "MTD" in line or
        "Mounting image" in line or "xip_tiny_pic_xip" in line)]
    map_lines = [line for line in lines if "APP-XIP: MAP " in line]
    exec_lines = [line for line in lines if "APP-XIP: EXEC " in line]
    output_lines = [line for line in lines if "XIP-TINY-OK" in line]
    iteration_pass_lines = [line for line in lines
                            if re.search(r"APP-XIP-GUEST: iteration=\d+ exit=0 PASS", line)]
    expected_entry = manifest["nor"]["expected_entry_address"]
    expected_text = manifest["nor"]["expected_text_start_address"]

    map_addresses = []
    for line in map_lines:
        match = re.search(
            r"text=([0-9a-fA-F]+)-([0-9a-fA-F]+) entry=([0-9a-fA-F]+) "
            r"data=([0-9a-fA-F]+)-([0-9a-fA-F]+) bss=([0-9a-fA-F]+)-([0-9a-fA-F]+)",
            line)
        if match:
            values = [int(value, 16) for value in match.groups()]
            map_addresses.append({
                "text_start": values[0], "text_end": values[1],
                "entry": values[2], "data_start": values[3],
                "data_end": values[4], "bss_start": values[5],
                "bss_end": values[6],
            })

    expected_xip_range = (0x10191000, 0x101FC000)
    expected_runs = 2
    mappings_valid = ((len(map_addresses) >= expected_runs if expect_busybox_pipeline
                       else len(map_addresses) == expected_runs) and
                      all(
        item["text_start"] == expected_text and item["entry"] == expected_entry and
        expected_xip_range[0] <= item["text_start"] < expected_xip_range[1] and
        item["data_start"] <= item["data_end"] and
        item["bss_start"] == item["data_end"] and
        item["data_start"] < RAM_END and item["bss_end"] < RAM_END
        for item in map_addresses))
    app_exec = []
    for line in exec_lines:
        match = re.search(
            r"entry=([0-9a-fA-F]+) stack=([0-9a-fA-F]+) argc=(\d+) envc=(\d+)",
            line)
        if match and int(match.group(1), 16) == expected_entry:
            app_exec.append({
                "entry": int(match.group(1), 16),
                "stack": int(match.group(2), 16),
                "argc": int(match.group(3)),
                "envc": int(match.group(4)),
            })
    mappings_valid = mappings_valid and len(map_addresses) == len(app_exec)
    expected_argc = 4 if expect_busybox_pipeline else 3
    if expect_busybox_pipeline:
        app_runs = [item for item in app_exec if item["argc"] == expected_argc]
        applet_runs = [item for item in app_exec if item["argc"] == 2]
        stack_valid = (len(app_runs) == expected_runs and len(applet_runs) == 4 and
                       len(app_exec) == 6 and
                       all(0 < item["stack"] < RAM_END and item["envc"] == 2
                           for item in app_runs) and
                       all(0 < item["stack"] < RAM_END and item["envc"] == 4
                           for item in applet_runs))
    else:
        stack_valid = (len(app_exec) == expected_runs and all(
            0 < item["stack"] < RAM_END and item["argc"] == expected_argc and
            item["envc"] == 2 for item in app_exec))
    pipeline_passed = any(
        "APP-XIP-GUEST: PASS BusyBox GOTPIC Hush pipeline" in line
        for line in lines)
    passed = (
        error is None and
        any("APP-XIP-GUEST: mounted direct NOR ROMFS read-only" in line for line in lines) and
        any("APP-XIP-GUEST: write-open rejected" in line for line in lines) and
        any("APP-XIP-GUEST: PASS repeated direct XIP" in line for line in lines) and
        (not expect_busybox_pipeline or pipeline_passed) and
        len(iteration_pass_lines) == 2 and mappings_valid and stack_valid
    )
    result = {
        "schema": "lavos-app-xip-actual-guest-v1",
        "guest_execution": True,
        "physical_hardware_verified": False,
        "passed": passed,
        "error": error,
        "image": str(image_path),
        "image_bytes": len(image),
        "image_sha256": hashlib.sha256(image).hexdigest(),
        "virtual_nor": str(nor_path.resolve()),
        "virtual_nor_sha256": hashlib.sha256(nor_path.read_bytes()).hexdigest(),
        "placement_manifest": str(manifest_path.resolve()),
        "expected_text_start_address": "0x%08x" % expected_text,
        "expected_entry_address": "0x%08x" % expected_entry,
        "actual_mappings": map_addresses,
        "actual_exec_records": exec_lines,
        "application_exec_addresses": app_exec,
        "stack_arguments_environment_passed": stack_valid,
        "busybox_hush_pipeline_expected": expect_busybox_pipeline,
        "busybox_hush_pipeline_passed": pipeline_passed,
        "app_output_records": output_lines,
        "iteration_pass_records": iteration_pass_lines,
        "app_repetitions": len(iteration_pass_lines),
        "memory_map_passed": mappings_valid,
        "guest_instruction_count": cpu.instruction_count,
        "pc_after_run": "0x%08x" % cpu.reg(UC_ARM_REG_PC),
        "pc_samples": [{**item, "pc": "0x%08x" % item["pc"]}
                       for item in cpu.pc_samples[-20:]],
        "trace_words": ["0x%08x" % value for value in struct.unpack(
            "<7I", cpu.read(0x00003000, 28))],
        "initcall_trace_words": ["0x%08x" % value for value in struct.unpack(
            "<4I", cpu.read(0x00003100, 16))],
        "instruction_budget": instruction_budget,
        "elapsed_seconds_host_only": round(elapsed, 3),
        "relevant_kernel_log": relevant,
        "all_kernel_log_lines": lines,
        "limitations": [
            "LavEmu uses an ARM926 Unicorn candidate rather than the physical ARM7EJ-S.",
            "This verifies actual Linux guest execution and address placement in LavEmu, not hardware acceptance.",
        ],
    }
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build_dir", type=Path)
    parser.add_argument("nor_image", type=Path)
    parser.add_argument("placement_manifest", type=Path)
    parser.add_argument("--instructions", type=int, default=100_000_000)
    parser.add_argument("--result", type=Path, required=True)
    parser.add_argument("--expect-busybox-pipeline", action="store_true",
                        help="require two successful direct-NOR GOTPIC Hush pipelines")
    args = parser.parse_args()
    if args.instructions <= 0:
        parser.error("instruction budget must be positive")
    result = run(args.build_dir, args.nor_image, args.placement_manifest,
                 args.instructions, args.expect_busybox_pipeline)
    args.result.parent.mkdir(parents=True, exist_ok=True)
    args.result.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8")
    print("passed=%s guest_instructions=%d app_runs=%d error=%r" % (
        result["passed"], result["guest_instruction_count"],
        result["app_repetitions"], result["error"]))
    for line in result["relevant_kernel_log"]:
        print(line)
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
