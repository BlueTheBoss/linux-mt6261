"""Bounded direct-entry probe for the existing LavOS raw Image."""

import hashlib
import json
import struct
import time
from pathlib import Path

from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_R0, UC_ARM_REG_R1
from unicorn.arm_const import UC_ARM_REG_R2, UC_ARM_REG_PC

from .cpu import ArmCpu, CpuFault

IMAGE_BASE = 0x00008000
ATAGS_BASE = 0x00002000
TRACE_BASE = 0x00003000
TRACE_MAGIC = 0x4c415654
MACHINE_ID = 0x4c415631
SOFTWARE_CPU_ID = 0x4c415637
RAM_END = 0x003fb000


def direct_image_probe(image_path, instruction_count=100000):
    image_path = Path(image_path)
    image = image_path.read_bytes()
    if not image:
        raise ValueError("raw Image is empty")
    if IMAGE_BASE + len(image) > 0x00200000:
        raise ValueError("Image overlaps the established package staging base")

    cpu = ArmCpu()
    cpu.write(IMAGE_BASE, image)
    # Same CORE/MEM/NONE ATAG sequence as the existing volatile loader.
    tags = (5, 0x54410001, 1, 4096, 0,
            4, 0x54410002, RAM_END, 0,
            0, 0)
    cpu.write(ATAGS_BASE, struct.pack("<11I", *tags))
    cpu.set_reg(UC_ARM_REG_CPSR, 0xD3)  # ARM SVC, IRQ/FIQ masked
    cpu.set_reg(UC_ARM_REG_R0, 0)
    cpu.set_reg(UC_ARM_REG_R1, MACHINE_ID)
    cpu.set_reg(UC_ARM_REG_R2, ATAGS_BASE)

    started = time.monotonic()
    error = None
    try:
        cpu.run(IMAGE_BASE, count=instruction_count)
    except CpuFault as exc:
        error = str(exc)
    elapsed = time.monotonic() - started
    trace = struct.unpack("<7I", cpu.read(TRACE_BASE, 28))
    reached = trace[0] == TRACE_MAGIC and trace[1] == 1 and trace[2] in (4, 6, 7)
    return {
        "mode": "direct-image; skips SYSRAM stage and BootROM protocol",
        "backend": "Unicorn 2.1.4 ARM926 candidate with LavEmu CP15 guard",
        "image": str(image_path),
        "image_bytes": len(image),
        "image_sha256": hashlib.sha256(image).hexdigest(),
        "instruction_budget": instruction_count,
        "elapsed_seconds_host_only": round(elapsed, 6),
        "pc_after_run": "0x%08x" % cpu.reg(UC_ARM_REG_PC),
        "trace_words": ["0x%08x" % word for word in trace],
        "trace_checkpoint": trace[2] if trace[0] == TRACE_MAGIC else None,
        "trace_checkpoint_name": {4: "start_kernel C entry",
                                  6: "CIRQ initialized",
                                  7: "GPT tick"}.get(trace[2], "unknown"),
        "start_kernel_checkpoint_reached": reached,
        "mmio_events": [event for device in cpu.mmio.devices
                        for event in getattr(device, "events", [])],
        "error": error,
        "hardware_verified": False,
    }


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--instructions", type=int, default=100000)
    args = parser.parse_args(argv)
    if args.instructions <= 0:
        parser.error("--instructions must be positive")
    result = direct_image_probe(args.image, args.instructions)
    print(json.dumps(result, indent=2))
    return 0 if result["start_kernel_checkpoint_reached"] else 1
