#!/usr/bin/env python3
"""Run the actual Linux guest against the disposable SD rootfs fault matrix."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "emulator"))
from lavemu.regression import guest_result_passes  # noqa: E402


CASES = (
    ("no-card", None),
    ("invalid-partition-table", "invalid-partition-table.img"),
    ("invalid-romfs", "invalid-romfs.img"),
    ("missing-init", "missing-init.img"),
    ("missing-shell", "missing-shell.img"),
    ("bad-init-executable", "bad-init-executable.img"),
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run_case(image: Path, fixture_dir: Path, name: str, fixture: str | None,
             instructions: int, output_dir: Path) -> dict:
    command = [
        sys.executable, "-m", "lavemu", "direct-image", str(image),
        "--instructions", str(max(instructions, 60_000_000)),
        "--instructions-per-tick", "10000",
        "--execution-profile", "accelerated", "--allow-upll-word-access",
        "--lcd-panel", "lcd-002", "--usb-host-recovery",
    ]
    if fixture is None:
        command += ["--msdc-profile", "no-card"]
    else:
        command += ["--msdc-profile", "verified-a3-r2", "--sd-image",
                    str(fixture_dir / fixture)]
    env = os.environ.copy()
    old_pythonpath = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = str(ROOT / "emulator") + (
        os.pathsep + old_pythonpath if old_pythonpath else "")
    result = subprocess.run(command, cwd=ROOT, env=env, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            timeout=300, check=False)
    try:
        guest = json.loads(result.stdout)
    except json.JSONDecodeError:
        return {
            "case": name, "passed": False, "exit_code": result.returncode,
            "command": command, "error": "LavEmu did not return JSON",
            "output_tail": result.stdout[-4000:], "hardware_verified": False,
        }
    guest_file = output_dir / (name + ".guest.json")
    guest_file.write_text(json.dumps(guest, indent=2, sort_keys=True) + "\n",
                          encoding="utf-8")
    passed = result.returncode == 0 and guest_result_passes("recovery", guest)
    return {
        "case": name, "fixture": fixture,
        "fixture_sha256": sha256(fixture_dir / fixture) if fixture else None,
        "passed": passed, "exit_code": result.returncode,
        "command": command, "guest_file": guest_file.name,
        "guest_file_sha256": sha256(guest_file),
        "guest_image_sha256": guest.get("image_sha256"),
        "instruction_count": guest.get("instruction_count"),
        "start_kernel_checkpoint_reached": guest.get("start_kernel_checkpoint_reached"),
        "error": guest.get("error"),
        "serial_host_commands_hex": guest.get("virtual_usb_host_ep1_out", []),
        "serial_guest_packets_hex": guest.get("virtual_usb_host_ep1_in_packets", []),
        "serial_integrity_errors": guest.get("virtual_usb_serial_integrity_errors", []),
        "virtual_msdc_command_count": len(guest.get("virtual_msdc_commands", [])),
        "root_identity": "root=/ source=unconfirmed f_type=0x858458f6",
        "hardware_verified": False,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", type=Path, required=True)
    parser.add_argument("--fixture-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--instructions", type=int, default=60_000_000)
    args = parser.parse_args(argv)
    image, fixture_dir, output_dir = (p.resolve() for p in
                                      (args.image, args.fixture_dir, args.output_dir))
    if not image.is_file():
        parser.error("--image must be an existing regular file")
    for _, fixture in CASES:
        if fixture and not (fixture_dir / fixture).is_file():
            parser.error("missing recovery fixture: " + str(fixture_dir / fixture))
    output_dir.mkdir(parents=True, exist_ok=True)
    cases = []
    for name, fixture in CASES:
        try:
            cases.append(run_case(image, fixture_dir, name, fixture,
                                  args.instructions, output_dir))
        except (OSError, subprocess.TimeoutExpired) as exc:
            cases.append({"case": name, "passed": False, "error": str(exc),
                          "hardware_verified": False})
    result = {
        "schema": "lavos-root-recovery-guest-matrix-v1",
        "image": str(image), "image_sha256": sha256(image),
        "instructions_budget": max(args.instructions, 60_000_000),
        "fixture_dir": str(fixture_dir), "hardware_verified": False,
        "cases": cases, "passed": all(case.get("passed") for case in cases),
    }
    (output_dir / "matrix.json").write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
