#!/usr/bin/env python3
"""Compile and run G.711 mu-law decode vectors on host and LavEmu ARMv5TE."""
from __future__ import annotations
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

SOURCE = Path(__file__).with_name("decode_bench.c")
GUEST_BASE = 0x1000
GUEST_RESULT_ADDRESS = 0x6000
GUEST_RETURN_ADDRESS = 0x7000
GUEST_REPETITIONS = 8
SAMPLE_COUNT = 256


def decode_reference(code: int) -> int:
    value = (~code) & 0xff
    magnitude = ((value & 0x0f) << 3) + 0x84
    magnitude <<= (value & 0x70) >> 4
    return 0x84 - magnitude if value & 0x80 else magnitude - 0x84


def digest_values(values: list[int]) -> tuple[int, int]:
    total = 0
    digest = 2166136261
    for sample in values:
        total = (total + sample) & 0xffffffff
        bits = sample & 0xffff
        digest = ((digest ^ (bits & 0xff)) * 16777619) & 0xffffffff
        digest = ((digest ^ (bits >> 8)) * 16777619) & 0xffffffff
    return total, digest


def run_checked(command: list[str], *, env=None) -> str:
    result = subprocess.run(command, check=True, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
    return result.stdout


def build_host(output: Path, compiler: str) -> None:
    run_checked([compiler, "-O2", "-std=c99", "-Wall", "-Wextra", "-Werror",
                 str(SOURCE), "-o", str(output)])


def build_guest(directory: Path, compiler: str, objcopy: str, nm: str) -> tuple[Path, int]:
    elf = directory / "decode_bench_guest.elf"
    binary = directory / "decode_bench_guest.bin"
    run_checked([compiler, "-O2", "-std=c99", "-Wall", "-Wextra", "-Werror",
                 "-ffreestanding", "-fno-builtin", "-fno-stack-protector",
                 "-fno-unwind-tables", "-fno-asynchronous-unwind-tables",
                 "-fno-pic", "-fno-pie", "-march=armv5te", "-marm",
                 "-mfloat-abi=soft", "-DDECODE_BENCH_GUEST", "-nostdlib",
                 "-Wl,--build-id=none", "-Wl,-Ttext=0x1000", "-Wl,-e,guest_entry",
                 str(SOURCE), "-o", str(elf)])
    run_checked([objcopy, "-O", "binary", str(elf), str(binary)])
    symbols = run_checked([nm, "-n", str(elf)])
    match = re.search(r"^([0-9a-fA-F]+)\s+[Tt]\s+guest_entry$", symbols, re.M)
    if not match:
        raise RuntimeError("could not find guest_entry symbol")
    return binary, int(match.group(1), 16)


def run_guest(binary_path: Path, entry: int, instruction_limit: int) -> dict:
    emulator_root = os.environ.get("LAVEMU_ROOT")
    if not emulator_root:
        candidate = SOURCE.parents[2] / "emulator"
        if candidate.is_dir():
            emulator_root = str(candidate)
    if not emulator_root:
        raise RuntimeError("could not locate emulator/; set LAVEMU_ROOT when running outside the checkout")
    sys.path.insert(0, emulator_root)
    from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_SP
    from lavemu.cpu import ArmCpu

    cpu = ArmCpu(sample_every=0)
    image = binary_path.read_bytes()
    if not image or GUEST_BASE + len(image) >= GUEST_RESULT_ADDRESS:
        raise RuntimeError("guest image is empty or overlaps result metadata")
    cpu.write(GUEST_BASE, image)
    cpu.set_reg(UC_ARM_REG_SP, 0x003ff000)
    cpu.set_reg(UC_ARM_REG_LR, GUEST_RETURN_ADDRESS)
    cpu.run(entry, until=GUEST_RETURN_ADDRESS, count=instruction_limit)
    raw = cpu.read(GUEST_RESULT_ADDRESS, 8 * 4)
    words = [int.from_bytes(raw[i:i + 4], "little") for i in range(0, len(raw), 4)]
    return {"words": words, "instructions": cpu.instruction_count,
            "image_bytes": len(image)}


def run_suite(*, iterations: int, instruction_limit: int, compiler: str,
              arm_compiler: str, objcopy: str, nm: str) -> dict:
    with tempfile.TemporaryDirectory(prefix="lavemu-decode-") as temp:
        directory = Path(temp)
        host = directory / "decode_bench_host"
        build_host(host, compiler)
        selftest = run_checked([str(host), "--selftest"]).strip()
        output = run_checked([str(host), "--dump"])
        host_values = [int(line) for line in output.splitlines()]
        expected_values = [decode_reference(code) for code in range(SAMPLE_COUNT)]
        if host_values != expected_values:
            raise AssertionError("host decoder differs from Python reference")
        timing_start = time.monotonic()
        host_timing = run_checked([str(host), "--bench", str(iterations)]).strip()
        host_wall = time.monotonic() - timing_start

        binary, entry = build_guest(directory, arm_compiler, objcopy, nm)
        guest = run_guest(binary, entry, instruction_limit)
        words = guest["words"]
        if len(words) != 8 or words[0] != 0x4d554c57:
            raise AssertionError("guest result metadata magic/shape mismatch")
        repeated = expected_values * GUEST_REPETITIONS
        expected_sum, expected_hash = digest_values(repeated)
        expected_samples = [expected_values[0], expected_values[128], expected_values[255]]
        expected_words = [0x4d554c57] + [value & 0xffffffff for value in expected_samples] + [
            expected_sum, expected_hash, GUEST_REPETITIONS,
            SAMPLE_COUNT * GUEST_REPETITIONS]
        if words != expected_words:
            raise AssertionError(f"guest output mismatch: {words!r} != {expected_words!r}")
        return {"selftest": selftest, "host_values_checked": len(host_values),
                "host_timing": host_timing, "host_wall_seconds": host_wall,
                "guest_words": words, "guest_instructions": guest["instructions"],
                "guest_samples": words[7], "guest_instructions_per_sample":
                    guest["instructions"] / words[7],
                "guest_image_bytes": guest["image_bytes"], "guest_entry": entry}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iterations", type=int, default=2_000_000)
    parser.add_argument("--instruction-limit", type=int, default=2_000_000)
    parser.add_argument("--cc", default=os.environ.get("CC", "gcc"))
    parser.add_argument("--arm-cc", default="arm-none-eabi-gcc")
    parser.add_argument("--objcopy", default="arm-none-eabi-objcopy")
    parser.add_argument("--nm", default="arm-none-eabi-nm")
    args = parser.parse_args()
    for executable in (args.cc, args.arm_cc, args.objcopy, args.nm):
        if shutil.which(executable) is None:
            parser.error(f"required executable not found: {executable}")
    if args.iterations <= 0 or args.instruction_limit <= 0:
        parser.error("iterations and instruction limit must be positive")
    result = run_suite(iterations=args.iterations,
                       instruction_limit=args.instruction_limit,
                       compiler=args.cc, arm_compiler=args.arm_cc,
                       objcopy=args.objcopy, nm=args.nm)
    print(f"host_selftest={result['selftest']}")
    print(f"host_vectors_checked={result['host_values_checked']}")
    print(f"{result['host_timing']}")
    print(f"host_runner_wall_seconds={result['host_wall_seconds']:.6f}")
    print(f"guest_entry=0x{result['guest_entry']:08X} image_bytes={result['guest_image_bytes']}")
    print(f"guest_magic=0x{result['guest_words'][0]:08X} guest_samples={result['guest_samples']}")
    print(f"guest_instructions={result['guest_instructions']} guest_instructions_per_sample={result['guest_instructions_per_sample']:.3f}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
