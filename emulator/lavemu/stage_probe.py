"""Execute the existing RAM stage and staged Linux package in LavEmu."""

import hashlib
import json
import struct
import time
from pathlib import Path

from unicorn import UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_PC

from .cpu import ArmCpu, CpuFault

STAGE_BASE = 0x70008800
STATUS_BASE = 0x7000A800
PACKAGE_BASE = 0x00200000
IMAGE_BASE = 0x00008000
TRACE_BASE = 0x00003000
PACKAGE_MAGIC = 0x4c415649
TRACE_MAGIC = 0x4c415654
REJECTION_STATUS = {"bad-remap": 0x101, "bad-cache": 0x102,
                    "bad-header": 0x103, "bad-source-crc": 0x104,
                    "bad-destination-crc": 0x105}


def stage_boot_probe(build_dir, stage_budget=200_000_000,
                     kernel_instruction_count=2_000_000,
                     instructions_per_tick=10000, fault_profile="none"):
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
    if fault_profile == "bad-remap":
        boot_setup.write(boot_setup.EMI_REMAP, 2, 0)
    elif fault_profile == "bad-cache":
        boot_setup.write(boot_setup.CACHE_CON, 2, 0x010f)
    elif fault_profile == "bad-header":
        cpu.write(PACKAGE_BASE, b"NOPE")
    elif fault_profile == "bad-source-crc":
        corrupt_at = PACKAGE_BASE + 16 + max(0, image_size // 2)
        cpu.write(corrupt_at, bytes((cpu.read(corrupt_at, 1)[0] ^ 1,)))
    elif fault_profile not in ("none", "bad-destination-crc"):
        raise ValueError("unknown stage fault profile: %s" % fault_profile)
    fault_injected = [False]
    if fault_profile == "bad-destination-crc":
        def corrupt_after_copy(uc, _access, address, size, value, _user):
            # The status store occurs after the byte copy and before the
            # destination CRC pass. This narrow MMIO-style write hook avoids
            # an instruction hook across the long CRC loops.
            if (address == STATUS_BASE and size == 4 and value == 7 and
                    not fault_injected[0]):
                address = IMAGE_BASE + image_size // 2
                original = bytes(uc.mem_read(address, 1))[0]
                uc.mem_write(address, bytes((original ^ 1,)))
                fault_injected[0] = True

        cpu.uc.hook_add(UC_HOOK_MEM_WRITE, corrupt_after_copy,
                        begin=STATUS_BASE, end=STATUS_BASE + 3)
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
    if (fault_profile in REJECTION_STATUS and
            status == REJECTION_STATUS[fault_profile] and
            error and error.startswith("untraced instruction budget exhausted")):
        # The stage intentionally returns before IMAGE_BASE on a rejected
        # package. Unicorn reports that expected early return as an `until`
        # boundary miss; report the guest rejection as the result instead.
        error = None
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
        "fault_profile": fault_profile,
        "fault_injected": fault_injected[0],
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


def stage_boot_selftest(build_dir, stage_budget=200_000_000):
    """Check the valid loader path and five guest-side rejection boundaries."""
    expected = {"none": 9, **REJECTION_STATUS}
    cases = []
    for profile, status in expected.items():
        result = stage_boot_probe(build_dir, stage_budget,
                                  kernel_instruction_count=1,
                                  fault_profile=profile)
        observed = int(result["stage_status"], 16)
        passed = observed == status
        if profile == "bad-destination-crc":
            passed = passed and result["fault_injected"]
        if profile == "none":
            passed = (passed and result["raw_kernel_entry_reached"] and
                      result["kernel_copy_matches_Image"])
        cases.append({"profile": profile, "expected_status": "0x%08x" % status,
                      "observed_status": result["stage_status"],
                      "raw_kernel_entry_reached": result["raw_kernel_entry_reached"],
                      "kernel_copy_matches_Image": result["kernel_copy_matches_Image"],
                      "passed": passed})
    return {"suite": "guest SYSRAM stage acceptance and reject paths",
            "hardware_verified": False, "cases": cases,
            "passed": all(item["passed"] for item in cases)}


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build_dir", type=Path)
    parser.add_argument("--stage-budget", type=int, default=200_000_000)
    parser.add_argument("--kernel-instructions", type=int, default=2_000_000)
    parser.add_argument("--instructions-per-tick", type=int, default=10000)
    parser.add_argument("--fault-profile", choices=("none", "bad-remap",
                       "bad-cache", "bad-header", "bad-source-crc",
                       "bad-destination-crc"), default="none")
    parser.add_argument("--selftest", action="store_true",
                        help="run valid and five expected stage rejection profiles")
    args = parser.parse_args(argv)
    if (args.stage_budget <= 0 or args.kernel_instructions <= 0 or
            args.instructions_per_tick <= 0):
        parser.error("instruction counts must be positive")
    if args.selftest:
        result = stage_boot_selftest(args.build_dir, args.stage_budget)
        print(json.dumps(result, indent=2))
        return 0 if result["passed"] else 1
    result = stage_boot_probe(args.build_dir, args.stage_budget,
                              args.kernel_instructions,
                              args.instructions_per_tick, args.fault_profile)
    print(json.dumps(result, indent=2))
    expected = {"none": "0x00000009", "bad-remap": "0x00000101",
                "bad-cache": "0x00000102", "bad-header": "0x00000103",
                "bad-source-crc": "0x00000104",
                "bad-destination-crc": "0x00000105"}[args.fault_profile]
    passed = (result["stage_status"] == expected and
              (args.fault_profile != "none" or
               (result["kernel_copy_matches_Image"] and
                result["start_kernel_checkpoint_reached"])))
    return 0 if passed else 1
