#!/usr/bin/env python3
"""Run native LavTest over scripted USB against actual Linux in LavEmu."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import uuid

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from lavtest import (ProtocolError, TARGET_RESULTS, parse_lavtest_line,
                     parse_protocol_batch, write_session_reports)  # noqa: E402


TARGETS = {
    "boot": ("HW-01", "S1-01"),
    "libc": ("HW-03", "LIBC-01"),
    "memory": ("HW-02", "S3-15"),
    "lcd": ("HW-04", "OPT-07"),
    "keypad": ("HW-06", "S1-08"),
    "led": ("HW-07", "S1-09"),
    "rtc": ("HW-08", "S1-10"),
    "battery": ("HW-09", "S1-11"),
    "usb": ("HW-10", "S1-05"),
    "mmc": ("HW-11", "S1-11"),
    "lavvm": ("HW-12", "S3-14"),
    "pty": ("HW-13", "S3-15"),
    "timer": ("HW-14", "S1-03"),
    "stability": ("HW-15", "S1-04"),
}


def expected_test_pairs(selected_targets: list[str]) -> list[tuple[str, str]]:
    targets = list(TARGET_RESULTS) if selected_targets == ["all"] else selected_targets
    unknown = [target for target in targets if target not in TARGET_RESULTS]
    if unknown:
        raise ValueError("unknown native LavTest target(s): " + ", ".join(unknown))
    return [pair for target in targets for pair in TARGET_RESULTS[target]]


def guest_profile_passed(exit_code: int, protocol_error: str | None,
                         records: list[dict]) -> bool:
    return (exit_code == 0 and protocol_error is None and bool(records) and
            all(record.get("state") == "PASS" for record in records))


def _pixels_sha256(pixels: list[int]) -> str:
    payload = b"".join(pixel.to_bytes(2, "big") for pixel in pixels)
    return hashlib.sha256(payload).hexdigest()


def expected_lcd_rect_windows() -> list[dict]:
    expected = []

    def add(x: int, y: int, width: int, height: int, pixels: list[int]) -> None:
        expected.append({
            "window": [x, y, x + width - 1, y + height - 1],
            "expected_pixels": width * height,
            "pixel_count": width * height,
            "pixel_sha256": _pixels_sha256(pixels),
        })

    colors = [0x0000, 0xFFFF, 0xF800, 0x07E0, 0x001F]
    for color in colors:
        add(16, 16, 16, 16, [color] * 256)
    add(36, 16, 16, 16,
        [0xFFFF if (x + y) & 1 else 0x0000
         for y in range(16) for x in range(16)])
    add(56, 16, 16, 16,
        [0x07E0 if y & 1 else 0xF800
         for y in range(16) for _x in range(16)])
    add(76, 16, 16, 16,
        [0x001F if x & 1 else 0xFFFF
         for _y in range(16) for x in range(16)])
    for x, y, color in ((0, 0, 0xF800), (120, 0, 0x07E0),
                        (0, 152, 0x001F), (120, 152, 0xFFFF)):
        add(x, y, 8, 8, [color] * 64)
    for index in range(5):
        add(56, 72, 16, 16, [colors[(index + 2) % len(colors)]] * 256)
    add(112, 144, 16, 16, [0x07E0] * 256)
    return expected


def expected_lcd_framebuffer_sha256() -> str:
    width, height = 128, 160
    pixels = [0x07FF] * (width * height)

    def paint(x: int, y: int, w: int, h: int, values: list[int]) -> None:
        for row in range(h):
            begin = (y + row) * width + x
            pixels[begin:begin + w] = values[row * w:(row + 1) * w]

    # Final iteration of the six five-pass benchmark workloads.
    paint(0, 0, width, height, [0x07FF] * (width * height))
    paint(0, 20, width, 10, [0xF81F] * (width * 10))
    paint(0, 80, width, 1, [0xFFE0] * width)
    paint(8, 8, 16, 16, [0x07FF] * 256)
    paint(32, 48, 64, 64, [0xF81F] * (64 * 64))
    paint(56, 72, 16, 16, [0xFFE0] * 256)
    # Rebuild the same 18 diagnostic windows in order for final panel state.
    paint(16, 16, 16, 16, [0x001F] * 256)
    paint(36, 16, 16, 16,
          [0xFFFF if (x + y) & 1 else 0x0000
           for y in range(16) for x in range(16)])
    paint(56, 16, 16, 16,
          [0x07E0 if y & 1 else 0xF800
           for y in range(16) for _x in range(16)])
    paint(76, 16, 16, 16,
          [0x001F if x & 1 else 0xFFFF
           for _y in range(16) for x in range(16)])
    for x, y, color in ((0, 0, 0xF800), (120, 0, 0x07E0),
                        (0, 152, 0x001F), (120, 152, 0xFFFF)):
        paint(x, y, 8, 8, [color] * 64)
    paint(56, 72, 16, 16, [0xFFFF] * 256)
    paint(112, 144, 16, 16, [0x07E0] * 256)
    return _pixels_sha256(pixels)


def validate_lcd_model(guest: dict) -> dict:
    lcd = guest.get("virtual_lcd") or {}
    history = lcd.get("window_history") or []
    expected = expected_lcd_rect_windows()
    actual = history[-len(expected):]
    window_match = actual == expected
    expected_pixel_bytes = 313600
    expected_ramwr_starts = 49
    framebuffer_hash = lcd.get("framebuffer_sha256")
    expected_framebuffer_hash = expected_lcd_framebuffer_sha256()
    checks = {
        "rect_window_sequence": window_match,
        "final_rgb565_framebuffer": framebuffer_hash == expected_framebuffer_hash,
        "pixel_payload_bytes": lcd.get("pixel_bytes_written") == expected_pixel_bytes,
        "ramwr_start_count": lcd.get("ramwr_start_count") == expected_ramwr_starts,
        "pixel_overflow": lcd.get("pixel_overflow") == 0,
    }
    return {
        "validation_level": "actual_linux_guest_under_lavemu_model",
        "passed": all(checks.values()), "checks": checks,
        "expected_rect_windows": len(expected),
        "actual_rect_windows": len(actual),
        "expected_total_pixel_bytes": expected_pixel_bytes,
        "actual_total_pixel_bytes": lcd.get("pixel_bytes_written"),
        "expected_ramwr_start_count": expected_ramwr_starts,
        "actual_ramwr_start_count": lcd.get("ramwr_start_count"),
        "expected_framebuffer_sha256": expected_framebuffer_hash,
        "actual_framebuffer_sha256": framebuffer_hash,
        "rect_windows": actual,
    }


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def collect_guest_results(serial_log: str, selected_targets: list[str],
                          session_id: str, artifact: str,
                          profile_id: str = "HW-A") -> tuple[list[dict], str | None]:
    expected_pairs = expected_test_pairs(selected_targets)
    expected_ids = {test_id for test_id, _ in expected_pairs}
    try:
        records = parse_protocol_batch(
            serial_log.splitlines(), expected_session=session_id,
            expected_profile=profile_id, expected_artifact=artifact)
        if {record["id"] for record in records} != expected_ids:
            raise ProtocolError("native LavTest result set differs from requested tests")
        return records, None
    except ProtocolError as exc:
        protocol_error = str(exc)
        starts = {}
        completed = {}
        for line in serial_log.splitlines():
            try:
                record = parse_lavtest_line(line)
            except ProtocolError:
                continue
            if not record or record.get("session_id") != session_id:
                continue
            if record.get("profile") != profile_id or record.get("artifact") != artifact:
                continue
            if record["phase"] == "start":
                starts.setdefault(record["id"], record)
            elif record["id"] in expected_ids:
                completed.setdefault(record["id"], record)
        records = list(completed.values())
        requirements = dict(expected_pairs)
        for test_id in sorted(expected_ids - set(completed)):
            start = starts.get(test_id)
            records.append({
                "protocol": 2, "session_id": session_id, "id": test_id,
                "requirement": requirements[test_id], "profile": profile_id,
                "artifact": artifact, "phase": "complete", "state": "ABORTED",
                "started_ms": start["started_ms"] if start else None,
                "completed_ms": None,
                "result": "diagnostic completion was not received",
                "measurements": "", "failure": protocol_error,
                "cleanup": "guest_completion_unconfirmed",
                "validation": "actual_linux_guest",
            })
        records.sort(key=lambda record: next(
            index for index, pair in enumerate(expected_pairs)
            if pair[0] == record["id"]))
        return records, protocol_error


def run(image: Path, output: Path, targets: list[str], instructions: int,
        include_lcd_model: bool = False, msdc_profile: str = "no-card",
        sd_image: Path | None = None, profile_id: str = "HW-A",
        msdc_data_fault: str | None = None,
        msdc_data_fault_opcode: int | None = None) -> dict:
    valid_msdc_profiles = {"none", "no-card", "unknown-r2",
                           "synthetic-wire-r2", "verified-a3-r2"}
    if msdc_profile not in valid_msdc_profiles:
        raise ValueError("unsupported virtual MSDC profile")
    if msdc_data_fault not in (None, "timeout", "crc"):
        raise ValueError("unsupported virtual MSDC data fault")
    if msdc_data_fault_opcode is not None and msdc_data_fault is None:
        raise ValueError("MSDC fault opcode requires a data fault")
    if msdc_data_fault is not None and (msdc_profile not in
                                        ("synthetic-wire-r2", "verified-a3-r2") or
                                        sd_image is None):
        raise ValueError("MSDC data fault requires an explicit virtual SD fixture")
    if sd_image is not None:
        sd_image = sd_image.resolve(strict=True)
        try:
            sd_image.relative_to(ROOT / "build/out")
        except ValueError as exc:
            raise ValueError("LavEmu SD fixtures must remain under build/out") from exc
        if not sd_image.is_file():
            raise ValueError("virtual SD fixture is not a regular file")
        if msdc_profile in ("none", "no-card", "unknown-r2"):
            raise ValueError("a virtual SD image requires a profile that exposes media")
    elif msdc_profile in ("synthetic-wire-r2", "verified-a3-r2"):
        raise ValueError("a virtual card profile requires --sd-image")
    manifest = json.loads((ROOT / "docs/acceptance/hardware_acceptance_bundle.json").read_text())
    profile = next(item for item in manifest["profiles"] if item["id"] == profile_id)
    artifact = sha256(image)
    if artifact != profile["sha256"]:
        raise ValueError(f"guest image does not match the reviewed {profile_id} manifest")
    session_id = "emu-" + uuid.uuid4().hex[:10]
    command_rows = []
    all_tests = targets == ["all"]
    selected_targets = list(TARGET_RESULTS) if all_tests else targets
    if all_tests:
        test_id, requirement = TARGETS["stability"]
        command = (f"exec /bin/lavtest run all -s {session_id} "
                   f"-p {profile_id} -a {artifact}")
        marker = (f"LAVTEST|2|{session_id}|{test_id}|{requirement}|{profile_id}|"
                  f"{artifact}|complete|")
        command_rows.append({"command": command, "expected": marker})
    else:
        for target in targets:
            test_id, requirement = TARGETS[target]
            command = (f"exec /bin/lavtest run {target} -s {session_id} "
                       f"-p {profile_id} -a {artifact}")
            marker = (f"LAVTEST|2|{session_id}|{test_id}|{requirement}|{profile_id}|"
                      f"{artifact}|complete|")
            command_rows.append({"command": command, "expected": marker})
    for row in command_rows:
        command = row["command"]
        if len(command) > 126:
            raise ValueError("generated native command exceeds LavSH input bound")

    output.mkdir(parents=True, exist_ok=True)
    script_path = output / "usb-command-script.json"
    script_path.write_text(json.dumps({
        "schema": "lavemu-usb-command-script-v1", "commands": command_rows,
    }, indent=2) + "\n", encoding="utf-8")
    command = [
        sys.executable, "-m", "lavemu", "direct-image", str(image),
        "--instructions", str(max(instructions, 60_000_000)),
        "--instructions-per-tick", "10000", "--execution-profile", "accelerated",
        "--allow-upll-word-access",
        # The HWA image enables the read-only RTC driver. Keep its MMIO fixture
        # explicit so ordinary boot without an RTC model still faults visibly.
        "--rtc-profile", "synthetic-progressing",
        "--msdc-profile", msdc_profile, "--usb-host-command-script", str(script_path),
    ]
    if sd_image is not None:
        command.extend(("--sd-image", str(sd_image)))
    if msdc_data_fault is not None:
        command.extend(("--msdc-data-fault", msdc_data_fault))
    if msdc_data_fault_opcode is not None:
        command.extend(("--msdc-data-fault-opcode", str(msdc_data_fault_opcode)))
    # This HWA image enables the LCD path, which writes the documented LCD
    # clock-gate clear register during output setup. Keep the explicit virtual
    # panel attached for every guest run so unrelated tests still boot the
    # same image without an unmodeled-MMIO abort.
    lcd_selected = all_tests or "lcd" in selected_targets
    command.extend(("--lcd-panel", "lcd-002"))
    if lcd_selected:
        command.extend(("--lcd-ppm", str(output / "lcd-final.ppm")))
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT / "emulator") + os.pathsep + env.get("PYTHONPATH", "")
    try:
        completed = subprocess.run(command, cwd=ROOT, env=env, text=True,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   timeout=300, check=False)
    except subprocess.TimeoutExpired as exc:
        partial = exc.stdout or ""
        if isinstance(partial, bytes):
            partial = partial.decode("utf-8", errors="replace")
        timeout_reason = "LavEmu exceeded the 300-second guest execution timeout"
        (output / "serial.log").write_text(partial, encoding="utf-8")
        records, protocol_error = collect_guest_results(
            partial, selected_targets, session_id, artifact, profile_id)
        protocol_error = timeout_reason + "; " + (protocol_error or
                                                    "guest process did not return")
        for record in records:
            if record["state"] == "ABORTED":
                record["failure"] = protocol_error
                record["cleanup"] = "guest_process_terminated_by_host_timeout"
        session_dir = ROOT / "build/out/hardware-acceptance/reports" / session_id
        events = [{"event": "guest_execution_timeout", "seconds": 300,
                   "partial_output_bytes": len(partial.encode("utf-8", errors="replace")),
                   "protocol_error": protocol_error}]
        write_session_reports(
            session_dir, session_id, profile_id, records, "", events, artifact,
            remaining_requirements=[record["requirement"] for record in records])
        timed_out = {
            "schema": "lavos-lavtest-guest-e2e-v1", "session_id": session_id,
            "profile": profile_id, "artifact_sha256": artifact,
            "msdc_profile": msdc_profile,
            "command": command, "commands": command_rows,
            "actual_linux_guest": False, "guest_execution_attempted": True,
            "kernel_booted": None, "guest_error": timeout_reason,
            "usb_ep0_enumeration_passed": None,
            "usb_ep1_commands_completed": False,
            "native_results_parsed": len(records),
            "native_result_states": {record["id"]: record["state"] for record in records},
            "report_directory": str(session_dir.relative_to(ROOT)),
            "protocol_validated": False, "protocol_error": protocol_error,
            "diagnostics_passed": False, "overall_guest_profile_passed": False,
            "guest_exit_code": None, "hardware_verified": False,
        }
        (output / "guest-timeout.json").write_text(
            json.dumps({"timeout_seconds": 300, "partial_output": partial}, indent=2) + "\n",
            encoding="utf-8")
        (output / "e2e.json").write_text(json.dumps(timed_out, indent=2) + "\n",
                                          encoding="utf-8")
        return timed_out
    try:
        guest = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        output_text = completed.stdout or ""
        (output / "lavemu-output.txt").write_text(output_text, encoding="utf-8")
        failure = "LavEmu did not return a structured guest report: " + str(exc)
        records, protocol_error = collect_guest_results(
            "", selected_targets, session_id, artifact, profile_id)
        protocol_error = failure + "; " + protocol_error
        for record in records:
            record["failure"] = protocol_error
            record["cleanup"] = "guest_report_unavailable"
        session_dir = ROOT / "build/out/hardware-acceptance/reports" / session_id
        events = [{"event": "guest_report_unavailable", "exit_code": completed.returncode,
                   "output_bytes": len(output_text.encode("utf-8", errors="replace")),
                   "output_tail": output_text[-2000:], "protocol_error": protocol_error}]
        write_session_reports(
            session_dir, session_id, profile_id, records, "", events, artifact,
            remaining_requirements=[record["requirement"] for record in records])
        failed = {
            "schema": "lavos-lavtest-guest-e2e-v1", "session_id": session_id,
            "profile": profile_id, "artifact_sha256": artifact,
            "msdc_profile": msdc_profile,
            "command": command, "commands": command_rows,
            "actual_linux_guest": False, "guest_execution_attempted": True,
            "kernel_booted": None, "guest_error": failure,
            "usb_ep0_enumeration_passed": None,
            "usb_ep1_commands_completed": False,
            "native_results_parsed": len(records),
            "native_result_states": {record["id"]: record["state"] for record in records},
            "report_directory": str(session_dir.relative_to(ROOT)),
            "protocol_validated": False, "protocol_error": protocol_error,
            "diagnostics_passed": False, "overall_guest_profile_passed": False,
            "guest_exit_code": completed.returncode, "hardware_verified": False,
        }
        (output / "e2e.json").write_text(json.dumps(failed, indent=2) + "\n",
                                          encoding="utf-8")
        return failed
    (output / "lavemu-output.txt").write_text(completed.stdout, encoding="utf-8")
    (output / "guest.json").write_text(json.dumps(guest, indent=2) + "\n",
                                       encoding="utf-8")

    packets = guest.get("virtual_usb_host_ep1_in_packets", [])
    serial_log = b"".join(bytes.fromhex(packet) for packet in packets).decode(
        "ascii", errors="replace")
    (output / "serial.log").write_text(serial_log, encoding="utf-8")
    records, protocol_error = collect_guest_results(
        serial_log, selected_targets, session_id, artifact, profile_id)
    lcd_model_validation = validate_lcd_model(guest) if lcd_selected else None
    if not guest.get("virtual_usb_serial_complete") or guest.get("virtual_usb_serial_integrity_errors"):
        protocol_error = protocol_error or "guest USB serial command sequence did not complete cleanly"

    session_dir = ROOT / "build/out/hardware-acceptance/reports" / session_id
    events = [{"event": "actual_linux_guest_boot", "guest_error": guest.get("error"),
               "guest_instructions": guest.get("instruction_count")},
              {"event": "native_lavtest_commands_complete", "targets": targets,
               "structured_results": len(records), "protocol_error": protocol_error,
       "usb_serial_complete": guest.get("virtual_usb_serial_complete")},
      *([{"event": "lavemu_lcd_pixel_model_validation",
          "validation": lcd_model_validation}] if lcd_model_validation else [])]
    report = write_session_reports(
        session_dir, session_id, profile_id, records, serial_log, events, artifact,
        remaining_requirements=[record["requirement"] for record in records
                                if record["state"] != "PASS"])
    e2e = {
        "schema": "lavos-lavtest-guest-e2e-v1", "session_id": session_id,
        "profile": profile_id, "artifact_sha256": artifact,
        "msdc_profile": msdc_profile,
        "msdc_data_fault": msdc_data_fault,
        "msdc_data_fault_opcode": msdc_data_fault_opcode,
        "command": command, "commands": command_rows,
        "actual_linux_guest": True,
        "kernel_booted": guest.get("start_kernel_checkpoint_reached") is True,
        "guest_error": guest.get("error"),
        "usb_ep0_enumeration_passed": guest.get("virtual_usb_enumeration_complete") is True,
        "usb_ep0_host_responses": guest.get("virtual_usb_host_responses", []),
        "usb_ep1_commands_completed": guest.get("virtual_usb_serial_complete") is True,
        "lcd_model_capture": guest.get("virtual_lcd_capture"),
        "lcd_model_validation": lcd_model_validation,
        "native_results_parsed": len(records),
        "native_result_states": {record["id"]: record["state"] for record in records},
        "report_directory": str(session_dir.relative_to(ROOT)),
        "protocol_validated": protocol_error is None,
        "protocol_error": protocol_error,
        "diagnostics_passed": protocol_error is None and
                              all(record["state"] == "PASS" for record in records),
        "emulator_process_completed_successfully": completed.returncode == 0,
        "overall_guest_profile_passed": guest_profile_passed(
            completed.returncode, protocol_error, records),
        "guest_exit_code": completed.returncode,
        "hardware_verified": False,
    }
    (output / "e2e.json").write_text(json.dumps(e2e, indent=2) + "\n",
                                      encoding="utf-8")
    return e2e


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", type=Path, required=True)
    parser.add_argument("--profile", default="HW-A",
                        help="reviewed acceptance bundle profile identity")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--tests", default="all")
    parser.add_argument("--instructions", type=int, default=120_000_000)
    parser.add_argument("--include-lcd-model", action="store_true",
                        help="keep the virtual LCD attached for a non-display test")
    parser.add_argument("--msdc-profile", default="no-card",
                        choices=("none", "no-card", "unknown-r2",
                                 "synthetic-wire-r2", "verified-a3-r2"))
    parser.add_argument("--sd-image", type=Path,
                        help="disposable virtual SD image under build/out; always read-only")
    parser.add_argument("--msdc-data-fault", choices=("timeout", "crc"),
                        help="inject a virtual driver error into an actual guest data request")
    parser.add_argument("--msdc-data-fault-opcode", type=int,
                        help="restrict fault injection to one SD command opcode")
    args = parser.parse_args()
    targets = ["all"] if args.tests == "all" else args.tests.split(",")
    if (not targets or len(set(targets)) != len(targets) or
            (targets != ["all"] and any(target not in TARGETS for target in targets)) or
            ("all" in targets and targets != ["all"])):
        parser.error("--tests must be all or a unique comma-separated LavTest subset")
    try:
        result = run(args.image.resolve(), args.output.resolve(), targets,
                     args.instructions, args.include_lcd_model,
                     args.msdc_profile, args.sd_image, args.profile,
                     args.msdc_data_fault, args.msdc_data_fault_opcode)
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
        print("LavTest guest E2E failed: " + str(exc), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0 if result["diagnostics_passed"] and result["overall_guest_profile_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
