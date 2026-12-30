"""Headless regression orchestration for the current LavEmu feature slice."""

import json
import os
from pathlib import Path
import subprocess
import sys
import time

from .bus import ScriptedUsbDevice

MSDC_COMMAND_SEQUENCE = [0, 8, 55, 41, 55, 41, 2]
MSDC_UNKNOWN_R2_ERROR = "MSDC0 R2 RESP0..3 ordering is unknown"


def guest_result_passes(profile, result):
    """Return whether a real guest probe met the selected profile contract."""
    if result.get("error") is not None or not result.get("start_kernel_checkpoint_reached"):
        return False
    if profile == "basic":
        return True
    if profile == "keypad":
        # The serial command path is the keypad test trigger; require its clean
        # transcript and all matrix transitions directly. Some USB host fixture
        # modes do not set the separate enumeration summary flag even though
        # the guest has completed the serial command exchange.
        if (not result.get("virtual_usb_serial_complete") or
                result.get("virtual_usb_serial_integrity_errors")):
            return False
        events = result.get("virtual_keypad_transitions", [])
        expected = [
            (word, bit, pressed)
            for word, bit, _code in ScriptedUsbDevice.KEYPAD_SCRIPT
            for pressed in (True, False)
        ]
        actual = [(event.get("word"), event.get("bit"), event.get("pressed"))
                  for event in events]
        return actual == expected
    if not result.get("virtual_usb_enumeration_complete"):
        return False
    if profile == "enumerate":
        return True
    if not result.get("virtual_usb_serial_complete"):
        return False
    if result.get("virtual_usb_serial_integrity_errors"):
        return False
    if profile == "serial":
        return True
    if profile == "led":
        events = result.get("virtual_keypad_led_events", [])
        writes = [(event.get("register"), event.get("value"))
                  for event in events if event.get("operation") == "write"]
        return (result.get("virtual_keypad_led_reset_value") == 0 and
                writes[-2:] == [(0xA0700C80, 3), (0xA0700C80, 0)])
    if profile == "rtc":
        events = result.get("virtual_rtc_events", [])
        expected_cycle = [0xA0710000 + offset for offset in
                          (0x14, 0x18, 0x1c, 0x20, 0x24, 0x28, 0x2c, 0x14)]
        actual = [event.get("address") for event in events]
        expected_values = [56, 34, 12, 29, 4, 2, 24, 56]
        values = [event.get("value") for event in events]
        return (len(actual) >= 2 * len(expected_cycle) and
                len(actual) % len(expected_cycle) == 0 and
                actual == expected_cycle * (len(actual) // len(expected_cycle)) and
                values == expected_values * (len(values) // len(expected_values)) and
                all(event.get("width") == 2 for event in events))
    if profile == "memory":
        meminfo = result.get("virtual_usb_serial_meminfo", [])
        uptime = result.get("virtual_usb_serial_uptime", [])
        return (len(meminfo) == 1 and len(uptime) == 2 and
                0 < meminfo[0].get("MemTotal", 0) <= 4096 and
                meminfo[0].get("MemFree", 4097) <= meminfo[0]["MemTotal"] and
                uptime[1] >= uptime[0])
    if profile == "rootfs":
        packets = result.get("virtual_usb_host_ep1_in_packets", [])
        output = b"".join(bytes.fromhex(packet) for packet in packets)
        return (result.get("virtual_usb_host_rootfs") is True and
                result.get("virtual_usb_serial_complete") is True and
                result.get("virtual_usb_serial_commands_verified") == 1 and
                not result.get("virtual_usb_serial_integrity_errors") and
                b"root=/ source=/dev/mmcblk0p1 type=romfs ro=1 f_type=0x7275" in output)
    if profile == "rootfs-apps":
        packets = result.get("virtual_usb_host_ep1_in_packets", [])
        output = b"".join(bytes.fromhex(packet) for packet in packets)
        return (result.get("virtual_usb_host_rootfs_apps") is True and
                result.get("virtual_usb_serial_complete") is True and
                result.get("virtual_usb_serial_commands_verified") == 3 and
                not result.get("virtual_usb_serial_integrity_errors") and
                len(result.get("virtual_usb_serial_meminfo", [])) == 1 and
                0 < result["virtual_usb_serial_meminfo"][0].get("MemTotal", 0) <= 4096 and
                b"root=/ source=/dev/mmcblk0p1 type=romfs ro=1 f_type=0x7275" in output and
                b"rootfs-applet-ok" in output)
    if profile == "hush":
        packets = result.get("virtual_usb_host_ep1_in_packets", [])
        output = b"".join(bytes.fromhex(packet) for packet in packets)
        return (result.get("virtual_usb_host_hush") is True and
                result.get("virtual_usb_serial_complete") is True and
                result.get("virtual_usb_serial_commands_verified") == len(ScriptedUsbDevice.HUSH_COMMANDS) and
                not result.get("virtual_usb_serial_integrity_errors") and
                len(result.get("virtual_usb_serial_meminfo", [])) == 1 and
                b"HUSH-OK" in output and
                b"rc=1" in output and
                b"exec exit=0" in output and
                b"redir-ok" in output)
    if profile == "recovery":
        packets = result.get("virtual_usb_host_ep1_in_packets", [])
        output = b"".join(bytes.fromhex(packet) for packet in packets)
        return (result.get("virtual_usb_host_recovery") is True and
                result.get("virtual_usb_serial_complete") is True and
                result.get("virtual_usb_serial_commands_verified") == 1 and
                not result.get("virtual_usb_serial_integrity_errors") and
                b"LavOS shell ready. Type help." in output and
                b"root=/ source=unconfirmed f_type=0x858458f6" in output)
    raise ValueError("unknown guest profile %r" % profile)


def msdc_result_passes(profile, result):
    """Validate the real guest's bounded MSDC diagnostic at known boundaries."""
    commands = result.get("virtual_msdc_commands", [])
    opcodes = [item.get("opcode") for item in commands]
    common = (result.get("start_kernel_checkpoint_reached") and
              opcodes == MSDC_COMMAND_SEQUENCE)
    if profile == "msdc-unknown-r2":
        return (common and MSDC_UNKNOWN_R2_ERROR in (result.get("error") or "") and
                result.get("trace_checkpoint_name") == "USB pull-up enabled")
    if profile == "msdc-synthetic-r2":
        return (common and result.get("error") is None and
                result.get("trace_checkpoint_name") == "init execution attempt")
    raise ValueError("unknown MSDC profile %r" % profile)


def _guest_summary(profile, result):
    return {
        "profile": profile,
        "passed": guest_result_passes(profile, result),
        "image": result.get("image"),
        "image_bytes": result.get("image_bytes"),
        "image_sha256": result.get("image_sha256"),
        "instruction_budget": result.get("instruction_budget"),
        "instruction_count": result.get("instruction_count"),
        "trace_checkpoint": result.get("trace_checkpoint"),
        "trace_checkpoint_name": result.get("trace_checkpoint_name"),
        "enumeration_complete": result.get("virtual_usb_enumeration_complete"),
        "serial_complete": result.get("virtual_usb_serial_complete"),
        "serial_commands_verified": result.get("virtual_usb_serial_commands_verified"),
        "serial_integrity_errors": result.get("virtual_usb_serial_integrity_errors", []),
        "keypad_transitions": result.get("virtual_keypad_transitions", []),
        "keypad_led_events": result.get("virtual_keypad_led_events", []),
        "keypad_led_virtual_reset_value": result.get(
            "virtual_keypad_led_reset_value"),
        "rtc_events": result.get("virtual_rtc_events", []),
        "meminfo": result.get("virtual_usb_serial_meminfo", []),
        "uptime": result.get("virtual_usb_serial_uptime", []),
        "msdc_profile": result.get("virtual_msdc_profile"),
        "msdc_commands": result.get("virtual_msdc_commands", []),
        "guest_error": result.get("error"),
        "hardware_verified": False,
    }


def run_regression(image=None, profile="basic", instructions=1_000_000,
                   stage_build_dir=None, stage_budget=200_000_000):
    """Run unit checks and optional real-guest/stage acceptance probes."""
    repo = Path(__file__).resolve().parents[2]
    emulator_root = repo / "emulator"
    tests = emulator_root / "tests"
    env = dict(os.environ)
    prior_path = env.get("PYTHONPATH")
    env["PYTHONPATH"] = str(emulator_root) + (os.pathsep + prior_path if prior_path else "")

    started = time.monotonic()
    unit = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", str(tests), "-q"],
        cwd=str(repo), env=env, text=True, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, check=False)
    records = [{"name": "python-unit-tests", "passed": unit.returncode == 0,
                "exit_code": unit.returncode, "output": unit.stdout.strip()}]

    if stage_build_dir:
        from .stage_probe import stage_boot_selftest
        stage = stage_boot_selftest(stage_build_dir, stage_budget)
        records.append({"name": "sysram-stage-selftest",
                        "passed": bool(stage.get("passed")),
                        "result": stage})

    if image:
        from .kernel_probe import direct_image_probe
        if profile == "msdc":
            unknown = direct_image_probe(image, instruction_count=instructions,
                                         msdc_profile="unknown-r2")
            synthetic_budget = min(instructions, 18_000_000)
            synthetic = direct_image_probe(image,
                                           instruction_count=synthetic_budget,
                                           msdc_profile="synthetic-wire-r2")
            for name, msdc_profile, guest in (
                    ("msdc-unknown-r2", "unknown-r2", unknown),
                    ("msdc-synthetic-r2", "synthetic-wire-r2", synthetic)):
                summary = _guest_summary("basic", guest)
                summary["profile"] = name
                summary["passed"] = msdc_result_passes(name, guest)
                summary["msdc_profile"] = msdc_profile
                summary["msdc_commands"] = guest.get("virtual_msdc_commands", [])
                records.append({"name": "actual-guest-" + name, **summary})
        else:
            kwargs = {"basic": {}, "enumerate": {"usb_host_enumerate": True},
                      "serial": {"usb_host_serial": True},
                      "keypad": {"usb_host_keypad": True},
                      "led": {"usb_host_led": True},
                      "rtc": {"usb_host_rtc": True},
                      "memory": {"usb_host_memory": True},
                      "rootfs": {"usb_host_rootfs": True},
                      "recovery": {"usb_host_recovery": True,
                                   "msdc_profile": "no-card"}}[profile]
            guest = direct_image_probe(image, instruction_count=instructions, **kwargs)
            records.append({"name": "actual-guest-image", **_guest_summary(profile, guest)})

    return {"schema": "lavemu-regression-v1",
            "elapsed_seconds_host_only": round(time.monotonic() - started, 6),
            "passed": all(item["passed"] for item in records),
            "records": records}


def write_result(path, result):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2) + "\n")
