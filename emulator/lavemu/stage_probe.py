"""Execute the existing RAM stage and staged Linux package in LavEmu."""

import hashlib
import json
import struct
import time
from pathlib import Path

from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_PC

from .cpu import ArmCpu, CpuFault

STAGE_BASE = 0x70008800
STATUS_BASE = 0x7000A800
PACKAGE_BASE = 0x00200000
IMAGE_BASE = 0x00008000
TRACE_BASE = 0x00003000
PACKAGE_MAGIC = 0x4c415649
TRACE_MAGIC = 0x4c415654


def stage_boot_probe(build_dir, stage_budget=200_000_000,
                     kernel_instruction_count=2_000_000,
                     instructions_per_tick=10000):
    """Run _start, C loader, CRC/copy, then a bounded raw kernel entry.

    The host checks package shape but the guest stage performs the actual
    validation, CRC passes, copy and handoff. This is direct emulation of the
    current SYSRAM stage, not BootROM execution or physical validation.
    """
    build_dir = Path(build_dir)
    package_path = build_dir / "handoff/staged-image.bin"
    image_path = build_dir / "arch/arm/boot/Image"
    candidates = (build_dir / "handoff/stage.bin",
                  build_dir / "handoff/diagnostic/stage-0.bin")
    stage_path = next((path for path in candidates if path.is_file()), None)
    if stage_path is None:
        raise FileNotFoundError("no existing base SYSRAM stage in %s" % build_dir)
    package = package_path.read_bytes()
    image = image_path.read_bytes()
    stage = stage_path.read_bytes()
    if len(package) < 16:
        raise ValueError("staging package is shorter than its four-word header")
    magic, image_size, end, expected_crc = struct.unpack_from("<4I", package)
    if (magic != PACKAGE_MAGIC or image_size != len(image) or
            end <= IMAGE_BASE or end > PACKAGE_BASE or
            image_size > len(package) - 16 or package[16:16 + image_size] != image):
        raise ValueError("host artifact shape/identity validation failed")

    cpu = ArmCpu(instructions_per_tick=instructions_per_tick)
    cpu.write(PACKAGE_BASE, package)
    cpu.write(STAGE_BASE, stage)
    # `setup_args()` in lavos_boot.py performs these writes before jump_da.
    boot_setup = next(item for item in cpu.mmio.devices
                      if item.__class__.__name__ == "BootMemorySetup")
    cpu.set_reg(UC_ARM_REG_CPSR, 0xd3)  # observed loader contract: SVC, IRQ/FIQ masked

    started = time.monotonic()
    error = None
    try:
        # The audited stage is polling/copy code and executes with IRQ/FIQ
        # masked. Skip only Python instruction callbacks during its long CRC
        # loops; strict MMIO, guest permissions and the raw-entry stop remain.
        cpu.run_untraced_to(STAGE_BASE, IMAGE_BASE, count=stage_budget)
    except CpuFault as exc:
        error = str(exc)
    stage_elapsed = time.monotonic() - started
    stage_entry_reached = cpu.reg(UC_ARM_REG_PC) == IMAGE_BASE
    # Capture before Linux starts: kernel initialization may legitimately
    # reclaim or overwrite image-resident memory after the entry handoff.
    copied = cpu.read(IMAGE_BASE, len(image))
    copied_matches = copied == image
    kernel_started = time.monotonic()
    if stage_entry_reached:
        try:
            cpu.run(IMAGE_BASE, count=kernel_instruction_count)
        except CpuFault as exc:
            error = (error + "; " if error else "") + str(exc)
    kernel_elapsed = time.monotonic() - kernel_started
    elapsed = time.monotonic() - started
    status = struct.unpack("<I", cpu.read(STATUS_BASE, 4))[0]
    trace = struct.unpack("<7I", cpu.read(TRACE_BASE, 28))
    status_names = {
        3: "C loader entry", 4: "cache/remap validated",
        5: "package header validated", 6: "source CRC validated",
        7: "kernel copy completed", 8: "destination CRC validated",
        9: "final Linux handoff", 0x101: "bad remap",
        0x102: "cache active", 0x103: "bad package header",
        0x104: "bad source CRC", 0x105: "bad destination CRC",
    }
    events = []
    for device in cpu.mmio.devices:
        if getattr(device, "events", None):
            device_events = device.events
            events.append({"device": type(device).__name__,
                           "count": len(device_events),
                           "first": device_events[:8],
                           "last": device_events[-2:] if len(device_events) > 8 else [],
                           "truncated": max(0, len(device_events) - 10)})
    return {
        "mode": "actual SYSRAM stage + package + bounded Linux execution",
        "hardware_verified": False,
        "backend": "Unicorn ARM926 candidate; not ARM7EJ-S fidelity",
        "build_dir": str(build_dir),
        "stage": {"path": str(stage_path), "bytes": len(stage),
                  "sha256": hashlib.sha256(stage).hexdigest()},
        "package": {"path": str(package_path), "bytes": len(package),
                    "sha256": hashlib.sha256(package).hexdigest(),
                    "guest_header_magic": "0x%08x" % magic,
                    "guest_image_size": image_size,
                    "guest_expected_crc32": "0x%08x" % expected_crc},
        "image": {"path": str(image_path), "bytes": len(image),
                  "sha256": hashlib.sha256(image).hexdigest()},
        "stage_instruction_budget_untraced": stage_budget,
        "stage_instructions_executed": "not counted (fast guest execution)",
        "kernel_instruction_budget_traced": kernel_instruction_count,
        "kernel_instructions_executed": cpu.instruction_count,
        "stage_untraced_elapsed_host_seconds": round(stage_elapsed, 3),
        "kernel_traced_elapsed_host_seconds": round(kernel_elapsed, 3),
        "elapsed_host_seconds": round(elapsed, 3),
        "raw_kernel_entry_reached": stage_entry_reached,
        "stage_status": "0x%08x" % status,
        "stage_status_name": status_names.get(status, "unknown"),
        "kernel_copy_matches_Image": copied_matches,
        "start_kernel_checkpoint_reached": (
            trace[0] == TRACE_MAGIC and trace[1] == 1 and trace[2] >= 4),
        "kernel_trace_words": ["0x%08x" % word for word in trace],
        "kernel_trace_checkpoint": trace[2] if trace[0] == TRACE_MAGIC else None,
        "guest_pc_after_run": "0x%08x" % cpu.reg(UC_ARM_REG_PC),
        "boot_register_events": boot_setup.events,
        "mmio_events": events,
        "cpu_exceptions": cpu.exception_events,
        "error": error,
    }


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build_dir", type=Path)
    parser.add_argument("--stage-budget", type=int, default=200_000_000)
    parser.add_argument("--kernel-instructions", type=int, default=2_000_000)
    parser.add_argument("--instructions-per-tick", type=int, default=10000)
    args = parser.parse_args(argv)
    if (args.stage_budget <= 0 or args.kernel_instructions <= 0 or
            args.instructions_per_tick <= 0):
        parser.error("instruction counts must be positive")
    result = stage_boot_probe(args.build_dir, args.stage_budget,
                              args.kernel_instructions,
                              args.instructions_per_tick)
    print(json.dumps(result, indent=2))
    passed = (result["stage_status"] == "0x00000009" and
              result["kernel_copy_matches_Image"] and
              result["start_kernel_checkpoint_reached"])
    return 0 if passed else 1
