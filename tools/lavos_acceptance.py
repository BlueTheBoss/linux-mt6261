#!/usr/bin/env python3
"""Run the reproducible LavOS host checks and optional real-guest LavEmu test.

This acceptance runner never accesses physical USB, NOR, SD, or the handset.
It does not build the kernel; select and build a configuration separately.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]


def _run(name, command, env):
    started = time.monotonic()
    try:
        result = subprocess.run(command, cwd=ROOT, env=env, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                check=False)
        record = {"name": name,
                  "state": "HOST_VALIDATED" if result.returncode == 0 else "FAILED",
                  "passed": result.returncode == 0, "exit_code": result.returncode,
                  "elapsed_seconds_host_only": round(time.monotonic() - started, 6),
                  "command": command, "output": result.stdout.strip()}
        if name == "lavemu-unit-and-guest":
            try:
                record["details"] = json.loads(result.stdout)
                del record["output"]
            except json.JSONDecodeError:
                pass
        return record
    except OSError as exc:
        return {"name": name, "state": "BLOCKED", "passed": False,
                "elapsed_seconds_host_only": round(time.monotonic() - started, 6),
                "command": command, "error": str(exc)}


def run_acceptance(image=None, profile="basic", instructions=1_000_000,
                   stage_build_dir=None):
    env = dict(os.environ)
    emulator = str(ROOT / "emulator")
    env["PYTHONPATH"] = emulator + (os.pathsep + env["PYTHONPATH"]
                                    if env.get("PYTHONPATH") else "")
    python = sys.executable
    records = []

    emulator_cmd = [python, "-m", "lavemu", "regression", "--profile", profile,
                    "--instructions", str(instructions)]
    if image is not None:
        emulator_cmd += ["--image", str(Path(image).resolve())]
    if stage_build_dir is not None:
        emulator_cmd += ["--stage-build-dir", str(Path(stage_build_dir).resolve())]
    emulator_result = _run("lavemu-unit-and-guest", emulator_cmd, env)
    if emulator_result["passed"] and (image is not None or stage_build_dir is not None):
        emulator_result["state"] = "EMULATOR_VALIDATED"
    records.append(emulator_result)

    commands = [
        ("firmware-literal-xrefs", [python, "-m", "unittest",
                                    "tools.test_firmware_literal_xrefs", "-q"]),
        ("hardware-spec", [python, "-m", "unittest",
                           "tools.test_validate_hardware_spec", "-q"]),
        ("application-packages", [python, "-m", "unittest",
                                  "tools.test_lavos_app_package", "-q"]),
        ("serial-initramfs", [python, "-m", "unittest",
                               "tools.test_lavos_serial_initramfs", "-q"]),
        ("gfh-audit", [python, "tools/mt6261/test_gfh_audit.py", "-q"]),
        ("gfh-container-scan", [python, "-m", "unittest",
                                "tools.test_gfh_scan", "-q"]),
        ("flash-layout", [python, "tools/mt6261/test_flash_layout_audit.py", "-q"]),
        ("virtual-nor-install", [python, "tools/mt6261/test_virtual_nor_install.py", "-q"]),
        ("transfer-protocol", [python, "tools/mt6261/test_lavos_xfer_protocol.py", "-q"]),
        ("serial-capture-harness", [python, "tools/mt6261/test_usb_serial_regression.py", "-q"]),
        ("lavxfer", ["make", "-C", "userspace/lavxfer", "check", "sanitize", "arm-check"]),
        ("lavvm", ["make", "-C", "userspace/lavvm", "check"]),
    ]
    records.extend(_run(name, command, env) for name, command in commands)
    image_sha256 = None
    if image is not None:
        digest = hashlib.sha256()
        with Path(image).open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        image_sha256 = digest.hexdigest()
    return {"schema": "lavos-host-acceptance-v1",
            "elapsed_seconds_host_only": round(
                sum(record.get("elapsed_seconds_host_only", 0) for record in records), 6),
            "guest_image": str(Path(image).resolve()) if image is not None else None,
            "guest_image_sha256": image_sha256,
            "profile": profile,
            "hardware_verified": False,
            "passed": all(record["passed"] for record in records),
            "records": records}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", type=Path,
                        help="optional raw Image to execute as an actual guest")
    parser.add_argument("--profile", choices=("basic", "enumerate", "serial", "keypad", "led", "rtc", "memory", "msdc"),
                        default="basic")
    parser.add_argument("--instructions", type=int, default=1_000_000)
    parser.add_argument("--stage-build-dir", type=Path)
    parser.add_argument("--result", type=Path, help="also write the JSON result")
    args = parser.parse_args(argv)
    if args.instructions <= 0:
        parser.error("--instructions must be positive")
    if args.profile != "basic" and args.image is None:
        parser.error("--image is required for non-basic guest profiles")
    if args.profile == "msdc" and args.instructions < 18_000_000:
        parser.error("the msdc profile requires at least 18000000 instructions")
    if args.image is not None and not args.image.is_file():
        parser.error("--image must name an existing regular file")
    result = run_acceptance(args.image, args.profile, args.instructions,
                            args.stage_build_dir)
    output = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.result is not None:
        args.result.parent.mkdir(parents=True, exist_ok=True)
        args.result.write_text(output, encoding="utf-8")
    sys.stdout.write(output)
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
