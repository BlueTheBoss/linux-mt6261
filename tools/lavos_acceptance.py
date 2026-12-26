#!/usr/bin/env python3
"""Consolidated LavOS acceptance runner.

Supports four explicit modes:
  quick    - fast host unit tests (no guest emulation, no physical USB)
  emulator - full emulator acceptance including actual Linux guest execution
  frontend - optional PySide6 offscreen frontend smoke test
  physical - verifies recorded physical artifact hashes/evidence (no USB access)

This runner never touches physical USB, NOR, SD, or the handset.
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

PHYSICAL_VERIFIED_RECORDS = [
    {
        "id": "SD-002-astra",
        "artifact": "mt6261-usb-dev-sd-native Image (Astra SD-002)",
        "sha256": "8bb9e8ed87216df391ab7dd104ac280e16a758463a34aff2c28835d20ec0ef6f",
        "state": "HARDWARE_VERIFIED",
        "notes": "Read-only /dev/mmcblk0, mmcblk0p1, 11 CMD17 reads, USB enum 12.592 s.",
    },
    {
        "id": "LED-001-integrated",
        "artifact": "mt6261-usb-dev-led Image",
        "sha256": "5dbaa08b6c6136e521b62c73c23baf7a4a545d0512efb8fda2c668987c735297",
        "state": "HARDWARE_VERIFIED",
        "notes": "Integrated LCD printk, fb0, keypad, USB, LED class; MemAvailable 1888 kB.",
    },
]


def _git_commit():
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def _sha256_file(path: Path):
    if not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _run(name, command, env, state_on_pass="HOST_VALIDATED", timeout=None):
    started = time.monotonic()
    try:
        result = subprocess.run(
            command, cwd=ROOT, env=env, text=True,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            check=False, timeout=timeout,
        )
        record = {
            "name": name,
            "state": state_on_pass if result.returncode == 0 else "FAILED",
            "passed": result.returncode == 0,
            "exit_code": result.returncode,
            "elapsed_seconds_host_only": round(time.monotonic() - started, 6),
            "command": command,
        }
        if name in ("lavemu-unit-and-guest", "lavemu-sd-native-guest"):
            try:
                record["details"] = json.loads(result.stdout)
            except json.JSONDecodeError:
                record["output"] = result.stdout.strip()[-4000:]
        else:
            record["output"] = result.stdout.strip()[-4000:]
        return record
    except subprocess.TimeoutExpired as exc:
        return {
            "name": name,
            "state": "BLOCKED",
            "passed": False,
            "elapsed_seconds_host_only": round(time.monotonic() - started, 6),
            "command": command,
            "error": f"timeout after {exc.timeout}s",
        }
    except OSError as exc:
        return {
            "name": name,
            "state": "BLOCKED",
            "passed": False,
            "elapsed_seconds_host_only": round(time.monotonic() - started, 6),
            "command": command,
            "error": str(exc),
        }


def _base_env():
    env = dict(os.environ)
    emulator = str(ROOT / "emulator")
    tools = str(ROOT / "tools")
    mt6261 = str(ROOT / "tools" / "mt6261")
    extra = [emulator, tools, mt6261]
    existing = env.get("PYTHONPATH")
    env["PYTHONPATH"] = os.pathsep.join(extra + ([existing] if existing else []))
    return env


def _quick_checks(env):
    py = sys.executable
    checks = [
        ("lavemu-unit", [py, "-m", "unittest", "discover", "-s", "emulator/tests", "-q"]),
        ("lavflash-unit", [py, "-m", "unittest", "discover", "-s", "tools/lavflash", "-t", "tools", "-q"]),
        ("msdc-host", [py, "tools/mt6261/test_msdc_host.py"]),
        ("mkromfs-unit", [py, "-m", "unittest", "tools/mt6261/test_mkromfs.py", "-q"]),
        ("firmware-literal-xrefs", [py, "-m", "unittest", "tools.test_firmware_literal_xrefs", "-q"]),
        ("hardware-spec", [py, "-m", "unittest", "tools.test_validate_hardware_spec", "-q"]),
        ("application-packages", [py, "-m", "unittest", "tools.test_lavos_app_package", "-q"]),
        ("serial-initramfs", [py, "-m", "unittest", "tools.test_lavos_serial_initramfs", "-q"]),
        ("gfh-audit", [py, "tools/mt6261/test_gfh_audit.py", "-q"]),
        ("gfh-container-scan", [py, "-m", "unittest", "tools.test_gfh_scan", "-q"]),
        ("flash-layout", [py, "tools/mt6261/test_flash_layout_audit.py", "-q"]),
        ("virtual-nor-install", [py, "tools/mt6261/test_virtual_nor_install.py", "-q"]),
        ("transfer-protocol", [py, "tools/mt6261/test_lavos_xfer_protocol.py", "-q"]),
        ("serial-capture-harness", [py, "tools/mt6261/test_usb_serial_regression.py", "-q"]),
        ("boot-progress", [py, "-m", "unittest", "tools.mt6261.test_lavos_boot_progress", "-q"]),
        ("usb-trace-audit", [py, "-m", "unittest", "tools.mt6261.test_usb_trace_audit", "-q"]),
        ("lavxfer", ["make", "-C", "userspace/lavxfer", "check", "sanitize", "arm-check"]),
        ("lavvm", ["make", "-C", "userspace/lavvm", "check"]),
    ]
    return [_run(name, cmd, env, "HOST_VALIDATED") for name, cmd in checks]


def _frontend_check(env, image: Path):
    fenv = dict(env)
    fenv["QT_QPA_PLATFORM"] = "offscreen"
    script = (
        "import sys; from pathlib import Path; "
        "from PySide6.QtWidgets import QApplication; "
        "from lavemu.frontend import LavEmuWindow; "
        f"app = QApplication([]); w = LavEmuWindow(image_path=Path({str(image)!r}), auto_start=False); "
        "w.show(); w.close(); print('frontend-smoke-ok')"
    )
    return _run("frontend-offscreen-smoke", [sys.executable, "-c", script], fenv, "HOST_VALIDATED", timeout=30)


def _physical_check(image: Path):
    current_hash = _sha256_file(image) if image else None
    matched = [r for r in PHYSICAL_VERIFIED_RECORDS if current_hash and r["sha256"] == current_hash]
    pending = []
    if current_hash and not matched:
        pending.append({
            "artifact": str(image),
            "sha256": current_hash,
            "state": "HARDWARE_PENDING",
            "reason": "Current artifact hash does not match any recorded physical verification.",
        })
    return {
        "name": "physical-evidence-audit",
        "state": "HARDWARE_VERIFIED" if matched else "HARDWARE_PENDING",
        "passed": True,
        "elapsed_seconds_host_only": 0.0,
        "current_image": str(image) if image else None,
        "current_image_sha256": current_hash,
        "verified_records": PHYSICAL_VERIFIED_RECORDS,
        "matched_current": matched,
        "pending": pending,
    }


def run_acceptance(mode="quick", image=None, profile="basic", instructions=1_000_000,
                   stage_build_dir=None, sd_image=None):
    env = _base_env()
    py = sys.executable
    records = []
    pending = []

    if mode == "quick":
        records.extend(_quick_checks(env))
    elif mode == "emulator":
        records.extend(_quick_checks(env))
        em_image = Path(image).resolve() if image is not None else (
            ROOT / "build/out/mt6261-usb-dev-sd-native/arch/arm/boot/Image"
        )
        em_sd = Path(sd_image).resolve() if sd_image is not None else (
            ROOT / "build/out/synthetic-sd-1024.img"
        )
        if em_image.is_file() and em_sd.is_file():
            guest_cmd = [
                py, "-m", "lavemu", "direct-image", str(em_image),
                "--instructions", str(max(instructions, 60_000_000)),
                "--instructions-per-tick", "10000",
                "--execution-profile", "accelerated",
                "--allow-upll-word-access",
                "--lcd-panel", "lcd-002",
                "--msdc-profile", "verified-a3-r2",
                "--sd-image", str(em_sd),
                "--usb-host-led",
            ]
            records.append(_run("lavemu-sd-native-guest", guest_cmd, env, "EMULATOR_VALIDATED", timeout=300))
        else:
            pending.append("lavemu-sd-native-guest (missing Image or synthetic SD fixture)")
        if stage_build_dir is not None:
            stage_cmd = [
                py, "-m", "lavemu", "stage-boot", str(Path(stage_build_dir).resolve()),
                "--selftest", "--stage-budget", "300000000",
            ]
            records.append(_run("lavemu-stage-selftest", stage_cmd, env, "EMULATOR_VALIDATED", timeout=120))
    elif mode == "frontend":
        em_image = Path(image).resolve() if image is not None else (
            ROOT / "build/out/mt6261-usb-dev-sd-native/arch/arm/boot/Image"
        )
        records.append(_frontend_check(env, em_image))
    elif mode == "physical":
        em_image = Path(image).resolve() if image is not None else (
            ROOT / "build/out/mt6261-usb-dev-sd-native/arch/arm/boot/Image"
        )
        audit = _physical_check(em_image)
        records.append(audit)
        pending.extend(audit.get("pending", []))
    else:
        # Backwards-compatible legacy single-shot mode
        emulator_cmd = [py, "-m", "lavemu", "regression", "--profile", profile,
                        "--instructions", str(instructions)]
        if image is not None:
            emulator_cmd += ["--image", str(Path(image).resolve())]
        if stage_build_dir is not None:
            emulator_cmd += ["--stage-build-dir", str(Path(stage_build_dir).resolve())]
        state = "EMULATOR_VALIDATED" if (image is not None or stage_build_dir is not None) else "HOST_VALIDATED"
        records.append(_run("lavemu-unit-and-guest", emulator_cmd, env, state))
        records.extend(_quick_checks(env))

    img_path = Path(image).resolve() if image is not None else None
    image_sha256 = _sha256_file(img_path) if img_path else None
    return {
        "schema": "lavos-host-acceptance-v2",
        "mode": mode,
        "source_commit": _git_commit(),
        "elapsed_seconds_host_only": round(
            sum(record.get("elapsed_seconds_host_only", 0) for record in records), 6
        ),
        "guest_image": str(img_path) if img_path is not None else None,
        "guest_image_sha256": image_sha256,
        "profile": profile,
        "hardware_verified": False,
        "pending": pending,
        "passed": all(record["passed"] for record in records),
        "records": records,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("quick", "emulator", "frontend", "physical", "legacy"),
                        default="quick")
    parser.add_argument("--image", type=Path,
                        help="optional raw Image to execute or audit")
    parser.add_argument("--sd-image", type=Path,
                        help="optional synthetic SD image for emulator mode")
    parser.add_argument("--profile",
                        choices=("basic", "enumerate", "serial", "keypad", "led", "rtc", "memory", "msdc"),
                        default="basic")
    parser.add_argument("--instructions", type=int, default=1_000_000)
    parser.add_argument("--stage-build-dir", type=Path)
    parser.add_argument("--result", type=Path, help="also write the JSON result")
    args = parser.parse_args(argv)
    if args.instructions <= 0:
        parser.error("--instructions must be positive")
    if args.mode == "legacy" and args.profile != "basic" and args.image is None:
        parser.error("--image is required for non-basic guest profiles")
    if args.image is not None and not args.image.is_file():
        parser.error("--image must name an existing regular file")
    result = run_acceptance(args.mode, args.image, args.profile, args.instructions,
                            args.stage_build_dir, args.sd_image)
    output = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.result is not None:
        args.result.parent.mkdir(parents=True, exist_ok=True)
        args.result.write_text(output, encoding="utf-8")
    sys.stdout.write(output)
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
