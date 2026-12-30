#!/usr/bin/env python3
"""Run the scripted keypad path in a native Linux guest under LavEmu."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "emulator"))
sys.path.insert(0, str(ROOT / "tools" / "mt6261"))

from keypad_audit import decode  # noqa: E402
from lavemu.kernel_probe import direct_image_probe  # noqa: E402
from lavemu.regression import guest_result_passes  # noqa: E402


def build_report(image: Path, instruction_budget: int,
                 execution_profile: str) -> dict:
    image = image.resolve()
    result = direct_image_probe(
        image, instruction_count=instruction_budget, usb_host_keypad=True,
        execution_profile=execution_profile)
    packets = result.get("virtual_usb_host_ep1_in_packets", [])
    serial = b"".join(bytes.fromhex(packet) for packet in packets)
    audit = decode(serial)
    profile_passed = guest_result_passes("keypad", result)
    passed = profile_passed and audit["first_scan_exact"]
    relpath = image.relative_to(ROOT).as_posix() if image.is_relative_to(ROOT) else str(image)
    return {
        "schema": "lavos-mt6261-keypad-guest-evidence-v1",
        "requirement": "HW-06 / S1-08 / INPUT-001 virtual portion",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "source": {
            "git_revision": subprocess.check_output(
                ["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"], text=True).strip(),
            "source_tree_dirty": bool(subprocess.check_output(
                ["git", "-C", str(ROOT), "status", "--porcelain"], text=True).strip()),
        },
        "artifact": {
            "path": relpath,
            "bytes": image.stat().st_size,
            "sha256": hashlib.sha256(image.read_bytes()).hexdigest(),
        },
        "environment": {
            "backend": "Unicorn 2.1.4 ARM926 candidate with LavEmu CP15 guard",
            "execution_profile": execution_profile,
            "hardware_verified": False,
        },
        "command": (
            "python3 tools/mt6261/run_keypad_guest_acceptance.py "
            f"--image {relpath} --instructions {instruction_budget} "
            f"--execution-profile {execution_profile}"
        ),
        "status": "EMULATOR_VALIDATED" if passed else "FAIL",
        "result": {
            "passed": passed,
            "start_kernel_checkpoint_reached": bool(result.get("start_kernel_checkpoint_reached")),
            "instruction_count": result.get("instruction_count"),
            "guest_error": result.get("error"),
            "usb_serial_complete": bool(result.get("virtual_usb_serial_complete")),
            "usb_serial_commands_verified": result.get("virtual_usb_serial_commands_verified", 0),
            "usb_serial_integrity_errors": result.get("virtual_usb_serial_integrity_errors", []),
            "virtual_matrix_transitions": len(result.get("virtual_keypad_transitions", [])),
            "ordered_keys": len(audit["expected_order"]),
            "event_scans": len(audit["scans"]),
            "first_scan_exact": audit["first_scan_exact"],
            "linux_input_events_in_scan": len(audit["scans"][0]["events"]) if audit["scans"] else 0,
            "event_contract": "mapped key press/release events with SYN_REPORT in documented order",
        },
        "limitations": [
            "Validates the scripted virtual KPD model and guest input-event path only; does not validate physical matrix wiring, electrical behavior, silicon debounce, rollover, or keypad-to-display latency.",
            "Unicorn ARM926 is a candidate backend, not physical ARM7EJ-S verification.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", type=Path,
                        default=ROOT / "build/out/mt6261-emulator-keypad/arch/arm/boot/Image")
    parser.add_argument("--instructions", type=int, default=50_000_000)
    parser.add_argument("--execution-profile", choices=("strict", "accelerated"),
                        default="accelerated")
    parser.add_argument("--report", type=Path,
                        help="also write the JSON result to this path")
    args = parser.parse_args()
    try:
        report = build_report(args.image, args.instructions, args.execution_profile)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
    output = json.dumps(report, indent=2) + "\n"
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(output)
    print(output, end="")
    return 0 if report["result"]["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
