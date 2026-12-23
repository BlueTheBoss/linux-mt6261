#!/usr/bin/env python3
"""One-command, RAM-only MT6261 Linux staging and handoff workflow."""

from __future__ import annotations

import argparse
import hashlib
import struct
import subprocess
import sys
import tempfile
import time
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MTK_DUMP = ROOT / "references/re-mt6261/mediatek_flash/mtk_dump"
OUT = ROOT / "build/out/mt6261"
IMAGE = OUT / "arch/arm/boot/Image"
PACKAGE = OUT / "handoff/staged-image.bin"
STAGE = OUT / "handoff/stage.bin"
IMAGE_BASE = 0x00008000
STAGING = 0x00200000
STAGE_BASE = 0x70008800
STAGE_STATUS = 0x7000A800
TRACE = 0x00003000
TRACE_SIZE = 28
PACKAGE_MAGIC = 0x4C415649
EXPECTED = {
    IMAGE: (816288, "9390afd84201692abc55979dfb0ca582d150d90ac3a3a7e0b80fabd075c3805f"),
    PACKAGE: (816304, "363bce59493550710a50d40ae91c1a0b970d0bc46fdad12f02aff58f133028c1"),
    STAGE: (488, "84334fd4601763c1afa00605ae35bb73c4170b59b85534fbd39cd749cca58ce3"),
}


def validate_artifacts() -> tuple[bytes, bytes, bytes]:
    contents = {}
    for path, (expected_size, expected_hash) in EXPECTED.items():
        if not path.is_file():
            raise RuntimeError(f"missing audited artifact: {path}")
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if len(data) != expected_size or digest != expected_hash:
            raise RuntimeError(
                f"artifact mismatch: {path.relative_to(ROOT)} has {len(data)} bytes, "
                f"SHA-256 {digest}"
            )
        contents[path] = data

    image = contents[IMAGE]
    package = contents[PACKAGE]
    stage = contents[STAGE]
    magic, image_size, resident_end, crc = struct.unpack_from("<4I", package)
    if magic != PACKAGE_MAGIC or image_size != len(image) or package[16:] != image:
        raise RuntimeError("staging package header or embedded Image mismatch")
    if crc != zlib.crc32(image) or not IMAGE_BASE < resident_end <= STAGING:
        raise RuntimeError("staging package CRC or resident-end check failed")
    if not stage or len(stage) > STAGE_STATUS - STAGE_BASE:
        raise RuntimeError("SYSRAM stage size is outside its audited bound")
    return image, package, stage


def device_present() -> bool:
    root = Path("/sys/bus/usb/devices")
    if not root.is_dir():
        return False
    for device in root.iterdir():
        try:
            if (device / "idVendor").read_text().strip().lower() == "0e8d" and (
                device / "idProduct"
            ).read_text().strip().lower() == "0003":
                return True
        except OSError:
            continue
    return False


def run_mtk(log, *args: str) -> None:
    if not MTK_DUMP.is_file():
        raise RuntimeError(f"missing legacy BootROM tool: {MTK_DUMP}")
    command = [str(MTK_DUMP), "--wait", "5", *args]
    log.write("$ " + " ".join(command) + "\n")
    log.flush()
    result = subprocess.run(command, cwd=ROOT, text=True, capture_output=True)
    output = result.stdout + result.stderr
    print(output, end="")
    log.write(output)
    log.flush()
    if result.returncode:
        raise RuntimeError(f"mtk_dump exited with status {result.returncode}")


def temp_word(directory: Path, name: str, value: int, width: int) -> Path:
    path = directory / name
    path.write_bytes(value.to_bytes(width, "little"))
    return path


def setup_commands(directory: Path) -> list[str]:
    """Return the already hardware-used, documented cache/remap sequence."""
    cache = temp_word(directory, "cache.bin", 0x010C, 2)
    invalidate = temp_word(directory, "invalidate.bin", 3, 4)
    remap = temp_word(directory, "remap.bin", 3, 2)
    return [
        "write16", "0xA0530000", "0", "2", str(cache),
        "write32", "0xA0530004", "0", "4", str(invalidate),
        "write16", "0xA0510000", "0", "2", str(remap),
    ]


def prepare(log, directory: Path, package: bytes, stage: bytes) -> None:
    package_path = directory / "staged-image.bin"
    stage_path = directory / "stage.bin"
    package_path.write_bytes(package)
    stage_path.write_bytes(stage)
    outputs = {
        "cache-read.bin": (0xA0530000, 2),
        "remap-read.bin": (0xA0510000, 2),
        "package-read.bin": (STAGING, len(package)),
        "stage-read.bin": (STAGE_BASE, len(stage)),
    }
    commands = [
        "connect",
        *setup_commands(directory),
        "send_da", str(package_path), hex(STAGING), "0",
        "send_da", str(stage_path), hex(STAGE_BASE), "0",
    ]
    for name, (address, size) in outputs.items():
        output = directory / name
        commands.extend(["read16" if size == 2 else "read32", hex(address), str(size), str(output)])
    run_mtk(log, *commands)
    for name, (address, size) in outputs.items():
        actual = (directory / name).read_bytes()
        expected = (
            (0x010C).to_bytes(2, "little") if name == "cache-read.bin" else
            (3).to_bytes(2, "little") if name == "remap-read.bin" else
            package if name == "package-read.bin" else stage
        )
        if actual != expected:
            raise RuntimeError(f"RAM readback mismatch at {address:#010x} ({size} bytes)")
        print(f"verified {size} bytes at {address:#010x}")


def collect(log, directory: Path) -> None:
    status_file = directory / "stage-status.bin"
    trace_file = directory / "kernel-trace.bin"
    try:
        run_mtk(
            log,
            "connect",
            "read32", hex(STAGE_STATUS), "4", str(status_file),
            "read32", hex(TRACE), str(TRACE_SIZE), str(trace_file),
        )
    except RuntimeError as exc:
        print(f"checkpoint readback unavailable: {exc}")
        (directory / "checkpoint-readback.txt").write_text(f"unavailable: {exc}\n")
        return
    status = int.from_bytes(status_file.read_bytes(), "little")
    trace = trace_file.read_bytes()
    (directory / "checkpoint-readback.txt").write_text(
        f"SYSRAM stage status: {status}\n"
        f"trace bytes: {len(trace)}\n"
        f"trace SHA-256: {hashlib.sha256(trace).hexdigest()}\n"
        f"trace hex: {trace.hex()}\n"
    )
    print(f"stage status readback: {status}")
    if len(trace) == TRACE_SIZE and int.from_bytes(trace[:4], "little") == 0x4C415654:
        checkpoint = int.from_bytes(trace[8:12], "little")
        print(f"kernel trace magic valid; checkpoint {checkpoint}")
    else:
        print("kernel trace magic absent/invalid; no Linux checkpoint claim")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Battery-assisted, RAM-only MT6261 Linux staging and handoff"
    )
    parser.add_argument(
        "command", choices=("status", "boot"),
        help="status checks sysfs only; boot stages, verifies, prepares, jumps and collects once",
    )
    args = parser.parse_args()
    if args.command == "status":
        present = device_present()
        print("0e8d:0003 detected" if present else "0e8d:0003 not detected")
        print("Detection does not prove BootROM protocol readiness or execution state")
        return 0 if present else 1

    stamp = time.strftime("%Y%m%d-%H%M%S")
    session = OUT / "hardware" / f"linux-ram-{stamp}"
    session.mkdir(parents=True, exist_ok=False)
    log_path = session / "host.log"
    try:
        image, package, stage = validate_artifacts()
        if not device_present():
            raise RuntimeError("BootROM 0e8d:0003 not detected; enter BootROM before running boot")
        print(f"validated Image {len(image)} B, package {len(package)} B, stage {len(stage)} B")
        print(f"session log: {log_path}")
        with tempfile.TemporaryDirectory(prefix="lavos-ram-boot-") as temp:
            directory = Path(temp)
            with log_path.open("w") as log:
                prepare(log, directory, package, stage)
                print("RAM staging readback passed; preparing cache/remap and jumping to SYSRAM stage")
                zero = temp_word(directory, "stage-status-zero.bin", 0, 4)
                run_mtk(
                    log,
                    "connect",
                    "write32", hex(STAGE_STATUS), "0", "4", str(zero),
                    *setup_commands(directory),
                    "jump_da", hex(STAGE_BASE),
                )
                print("jump command returned; attempting one bounded checkpoint collection")
                collect(log, directory)
        print(f"host log saved at {log_path}")
    except (OSError, subprocess.CalledProcessError, RuntimeError) as exc:
        print(f"lavos_boot: {exc}", file=sys.stderr)
        print(f"partial session log: {log_path}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
