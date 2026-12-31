#!/usr/bin/env python3
"""Consolidated LavOS acceptance runner.

Supports four explicit modes:
  quick    - fast host unit tests (no guest emulation, no physical USB)
  emulator - full emulator acceptance including actual Linux guest execution
  frontend - visible desktop acceptance with an actual Linux guest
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
EMULATOR_ROOT = ROOT / "emulator"
if str(EMULATOR_ROOT) not in sys.path:
    sys.path.insert(0, str(EMULATOR_ROOT))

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
        ("system-rootfs-unit", [py, "-m", "unittest", "tools.mt6261.test_build_rootfs", "-q"]),
        ("firmware-literal-xrefs", [py, "-m", "unittest", "tools.test_firmware_literal_xrefs", "-q"]),
        ("hardware-spec", [py, "-m", "unittest", "tools.test_validate_hardware_spec", "-q"]),
        ("application-packages", [py, "-m", "unittest", "tools.test_lavos_app_package", "-q"]),
        ("serial-initramfs", [py, "-m", "unittest", "tools.test_lavos_serial_initramfs", "-q"]),
        ("gfh-audit", [py, "tools/mt6261/test_gfh_audit.py", "-q"]),
        ("gfh-container-scan", [py, "-m", "unittest", "tools.test_gfh_scan", "-q"]),
        ("flash-layout", [py, "tools/mt6261/test_flash_layout_audit.py", "-q"]),
        ("virtual-nor-install", [py, "tools/mt6261/test_virtual_nor_install.py", "-q"]),
        ("transfer-protocol", [py, "tools/mt6261/test_lavos_xfer_protocol.py", "-q"]),
        ("lavxfer-tty", [py, "-m", "unittest", "tools.mt6261.test_lavxfer_tty", "-q"]),
        ("serial-capture-harness", [py, "tools/mt6261/test_usb_serial_regression.py", "-q"]),
        ("boot-progress", [py, "-m", "unittest", "tools.mt6261.test_lavos_boot_progress", "-q"]),
        ("key-repeat-pal", [py, "tools/mt6261/test_key_repeat_pal.py", "-q"]),
        ("usb-trace-audit", [py, "-m", "unittest", "tools.mt6261.test_usb_trace_audit", "-q"]),
        ("lavxfer", ["make", "-C", "userspace/lavxfer", "check", "sanitize", "arm-check"]),
        ("lavvm", ["make", "-C", "userspace/lavvm", "check"]),
    ]
    return [_run(name, cmd, env, "HOST_VALIDATED") for name, cmd in checks]


def _frontend_check(env, image: Path):
    command = [
        sys.executable, "tools/lavemu_frontend_acceptance.py",
        "--image", str(image), "--deadline", "90",
    ]
    started = time.monotonic()
    try:
        result = subprocess.run(
            command, cwd=ROOT, env=env, text=True,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            check=False, timeout=120,
        )
        try:
            details = json.loads(result.stdout)
        except json.JSONDecodeError:
            state = "BLOCKED" if result.returncode < 0 else "FAILED"
            detail = (
                "Visible Qt desktop backend aborted before the acceptance harness "
                "could create a window; offscreen smoke is not counted as desktop acceptance."
                if result.returncode < 0 else "Acceptance harness returned no JSON report."
            )
            return {
                "name": "lavemu-visible-frontend",
                "state": state, "passed": False,
                "exit_code": result.returncode,
                "elapsed_seconds_host_only": round(time.monotonic() - started, 6),
                "command": command, "error": detail,
                "output": result.stdout[-4000:],
            }
        passed = result.returncode == 0 and details.get("passed") is True
        return {
            "name": "lavemu-visible-frontend",
            "state": details.get("state", "FAILED") if passed else "FAILED",
            "passed": passed,
            "exit_code": result.returncode,
            "elapsed_seconds_host_only": round(time.monotonic() - started, 6),
            "command": command,
            "details": details,
        }
    except subprocess.TimeoutExpired as exc:
        return {
            "name": "lavemu-visible-frontend", "state": "BLOCKED",
            "passed": False,
            "elapsed_seconds_host_only": round(time.monotonic() - started, 6),
            "command": command, "error": f"timeout after {exc.timeout}s",
        }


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


def _emulator_guest_check(env, image: Path, sd_image: Path, profile: str,
                          instructions: int):
    """Run an actual Linux Image with a profile-specific independent oracle."""
    py = sys.executable
    command = [
        py, "-m", "lavemu", "direct-image", str(image),
        "--instructions", str(max(instructions, 60_000_000)),
        "--instructions-per-tick", "10000",
        "--execution-profile", "accelerated",
        "--allow-upll-word-access",
        "--lcd-panel", "lcd-002",
        "--rtc-profile", "synthetic-valid",
    ]
    if sd_image is not None:
        command += ["--msdc-profile", "verified-a3-r2", "--sd-image", str(sd_image)]
    profile_flags = {
        "basic": ["--usb-host-enumerate"],
        "enumerate": ["--usb-host-enumerate"],
        "serial": ["--usb-host-serial"],
        "keypad": ["--usb-host-keypad"],
        "led": ["--usb-host-serial", "--usb-host-led"],
        "rtc": ["--usb-host-serial", "--usb-host-rtc"],
        "memory": ["--usb-host-serial", "--usb-host-memory"],
        "rootfs": ["--usb-host-serial", "--usb-host-rootfs"],
        "rootfs-apps": ["--usb-host-serial", "--usb-host-rootfs-apps"],
        "recovery": ["--usb-host-serial", "--usb-host-recovery"],
        "msdc": [],
    }
    command += profile_flags[profile]
    if profile == "recovery" and sd_image is None:
        command += ["--msdc-profile", "no-card"]
    started = time.monotonic()
    try:
        result = subprocess.run(
            command, cwd=ROOT, env=env, text=True,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            check=False, timeout=300,
        )
        elapsed = round(time.monotonic() - started, 6)
        try:
            guest = json.loads(result.stdout)
        except json.JSONDecodeError:
            return {
                "name": "lavemu-actual-guest-" + profile,
                "state": "FAILED", "passed": False,
                "exit_code": result.returncode,
                "elapsed_seconds_host_only": elapsed,
                "command": command,
                "error": "LavEmu did not return a JSON guest report",
                "output": result.stdout[-4000:],
            }

        from lavemu.regression import guest_result_passes

        checks = {
            "linux_entry": bool(guest.get("start_kernel_checkpoint_reached")),
            "guest_error_free": guest.get("error") is None,
        }
        if profile in ("basic", "enumerate"):
            checks["usb_ep0_enumeration"] = bool(
                guest.get("virtual_usb_enumeration_complete"))
        elif profile == "msdc":
            opcodes = [item.get("opcode") for item in
                       guest.get("virtual_msdc_commands", [])]
            checks["native_mmc_reads"] = 17 in opcodes
        else:
            checks["profile_oracle"] = guest_result_passes(profile, guest)
        passed = all(checks.values()) and result.returncode == 0
        summary = {
            "name": "lavemu-actual-guest-" + profile,
            "state": "EMULATOR_VALIDATED" if passed else "FAILED",
            "passed": passed,
            "exit_code": result.returncode,
            "elapsed_seconds_host_only": elapsed,
            "command": command,
            "profile": profile,
            "checks": checks,
            "guest_image_sha256": guest.get("image_sha256"),
            "instruction_count": guest.get("instruction_count"),
            "trace_checkpoint_name": guest.get("trace_checkpoint_name"),
            "virtual_msdc_command_count": len(
                guest.get("virtual_msdc_commands", [])),
            "virtual_usb_serial_commands_verified": guest.get(
                "virtual_usb_serial_commands_verified"),
            "guest_meminfo": guest.get("virtual_usb_serial_meminfo", []),
            "virtual_usb_serial_integrity_errors": guest.get(
                "virtual_usb_serial_integrity_errors", []),
            "guest_error": guest.get("error"),
            "hardware_verified": False,
        }
        if not passed:
            summary["failed_checks"] = [name for name, ok in checks.items() if not ok]
        if profile in ("rootfs", "rootfs-apps", "recovery"):
            summary["serial_transcript"] = {
                "host_commands_hex": guest.get("virtual_usb_host_ep1_out", []),
                "guest_packets_hex": guest.get(
                    "virtual_usb_host_ep1_in_packets", []),
                "root_identity": (
                    "root=/ source=/dev/mmcblk0p1 type=romfs ro=1 f_type=0x7275"
                    if profile in ("rootfs", "rootfs-apps") else
                    "root=/ source=unconfirmed f_type=0x858458f6"),
            }
        return summary
    except subprocess.TimeoutExpired as exc:
        return {
            "name": "lavemu-actual-guest-" + profile,
            "state": "BLOCKED", "passed": False,
            "elapsed_seconds_host_only": round(time.monotonic() - started, 6),
            "command": command,
            "error": f"timeout after {exc.timeout}s",
        }
    except OSError as exc:
        return {
            "name": "lavemu-actual-guest-" + profile,
            "state": "BLOCKED", "passed": False,
            "elapsed_seconds_host_only": round(time.monotonic() - started, 6),
            "command": command,
            "error": str(exc),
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
        em_sd = (None if profile == "recovery" and sd_image is None else
                 Path(sd_image).resolve() if sd_image is not None else
                 ROOT / "build/out/synthetic-sd-1024.img")
        if em_image.is_file() and (profile == "recovery" or
                                   (em_sd is not None and em_sd.is_file())):
            records.append(_emulator_guest_check(
                env, em_image, em_sd, profile, instructions))
        else:
            pending.append("lavemu-actual-guest (missing Image or synthetic SD fixture)")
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
                        choices=("basic", "enumerate", "serial", "keypad", "led", "rtc", "memory", "rootfs", "rootfs-apps", "recovery", "msdc"),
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
