#!/usr/bin/env python3
"""Run equivalent actual Linux LavTest PTY workloads for SLAB/SLOB profiles."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from lavtest import parse_protocol_batch, write_session_reports  # noqa: E402


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(65536), b""):
            digest.update(block)
    return digest.hexdigest()


def run_profile(profile: dict, instructions: int) -> dict:
    image = ROOT / profile["image"]
    artifact = sha256(image)
    if artifact != profile["sha256"]:
        raise ValueError(f"artifact changed after manifest: {profile['profile']}")
    session = "o6" + {"slab_pty": "sp", "slab_no_pty": "sn",
                      "slob_pty": "lp", "slob_no_pty": "ln"}[profile["profile"]]
    output = ROOT / "build/out/slob-fourway/runs" / profile["profile"]
    output.mkdir(parents=True, exist_ok=True)
    targets = (("memory", "HW-02", "S3-15"), ("pty", "HW-13", "S3-15"))
    commands = []
    for target, test_id, requirement in targets:
        command = (f"exec /bin/lavtest run {target} -s {session} "
                   f"-p HW-SLOB -a {artifact}")
        if len(command) > 126:
            raise ValueError(f"{profile['profile']}: native command exceeds LavSH input bound")
        expected = (f"LAVTEST|2|{session}|{test_id}|{requirement}|HW-SLOB|"
                    f"{artifact}|complete|")
        commands.append({"command": command, "expected": expected})
    script = output / "usb-command-script.json"
    script.write_text(json.dumps({
        "schema": "lavemu-usb-command-script-v1",
        "commands": commands,
    }, indent=2) + "\n", encoding="utf-8")
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT / "emulator") + os.pathsep + env.get("PYTHONPATH", "")
    invocation = [
        sys.executable, "-m", "lavemu", "direct-image", str(image),
        "--instructions", str(max(instructions, 80_000_000)),
        "--instructions-per-tick", "10000", "--execution-profile", "accelerated",
        "--allow-upll-word-access", "--lcd-panel", "lcd-002",
        "--msdc-profile", "no-card",
        "--usb-host-command-script", str(script),
    ]
    process = subprocess.run(invocation, cwd=ROOT, env=env, text=True,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             timeout=600, check=False)
    try:
        guest = json.loads(process.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"{profile['profile']}: LavEmu did not return JSON: " +
                           process.stdout[-3000:]) from exc
    (output / "guest.json").write_text(json.dumps(guest, indent=2) + "\n",
                                       encoding="utf-8")
    idle_events = [event for event in guest.get("trace_stage_writes", [])
                   if event.get("value") == 15]
    if not idle_events:
        raise RuntimeError(f"{profile['profile']}: kernel did not record normal idle entry")
    serial = b"".join(bytes.fromhex(value)
                      for value in guest.get("virtual_usb_host_ep1_in_packets", []))
    serial_text = serial.decode("ascii", errors="replace")
    (output / "serial.log").write_text(serial_text, encoding="utf-8")
    records = parse_protocol_batch(
        serial_text.splitlines(), expected_session=session,
        expected_profile="HW-SLOB", expected_artifact=artifact)
    by_id = {record["id"]: record for record in records}
    if set(by_id) != {"HW-02", "HW-13"}:
        raise RuntimeError(f"{profile['profile']}: unexpected diagnostic records")
    report = write_session_reports(
        output / "report", session, "HW-SLOB", records, serial_text,
        events=[{"event": "actual_linux_guest_boot", "guest_error": guest.get("error"),
                 "guest_instructions": guest.get("instruction_count")},
                {"event": "native_memory_and_pty_diagnostics_complete",
                 "allocator": profile["allocator"], "pty_enabled": profile["pty"]}],
        artifact_id=artifact,
        remaining_requirements=[record["requirement"] for record in records
                                if record["state"] != "PASS"],
    )
    result = {
        "profile": profile["profile"], "allocator": profile["allocator"],
        "pty_enabled": profile["pty"], "image_sha256": artifact,
        "image_bytes": image.stat().st_size, "config_sha256": profile["config_sha256"],
        "actual_linux_guest": True, "guest_exit_code": process.returncode,
        "guest_error": guest.get("error"),
        "guest_instruction_count": guest.get("instruction_count"),
        "start_kernel_checkpoint_reached": guest.get("start_kernel_checkpoint_reached"),
        "normal_idle_entry": idle_events,
        "last_pc": guest.get("pc_after_run"),
        "initcall_trace": guest.get("initcall_trace"),
        "initcall_trace_words": guest.get("trace_words"),
        "virtual_usb_ep0_complete": guest.get("virtual_usb_enumeration_complete"),
        "usb_command_complete": guest.get("virtual_usb_serial_complete"),
        "usb_integrity_errors": guest.get("virtual_usb_serial_integrity_errors", []),
        "memory_result": by_id["HW-02"], "pty_result": by_id["HW-13"],
        "native_results": records,
        "report": str((output / "report").relative_to(ROOT)),
        "hardware_verified": False,
    }
    (output / "result.json").write_text(json.dumps(result, indent=2) + "\n",
                                        encoding="utf-8")
    return result


def main() -> int:
    manifest_path = ROOT / "build/out/slob-fourway/build-manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    profiles = manifest["profiles"]
    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = [executor.submit(run_profile, profile, 100_000_000)
                   for profile in profiles]
        results = [future.result() for future in as_completed(futures)]
    results.sort(key=lambda row: row["profile"])
    report = {
        "schema": "lavos-opt06-actual-guest-fourway-v1",
        "common_initramfs": "build/out/mt6261-hardware-acceptance/initramfs.list",
        "profiles": results,
        "hardware_verified": False,
        "decision": "pending actual guest outcomes; no physical allocator recommendation is inferred from emulator timing",
    }
    output = ROOT / "build/out/slob-fourway/guest-matrix.json"
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    outcomes_valid = len(results) == 4
    for row in results:
        expected_pty = "PASS" if row["pty_enabled"] else "BLOCKED"
        outcomes_valid = outcomes_valid and row["memory_result"]["state"] == "PASS"
        outcomes_valid = outcomes_valid and row["pty_result"]["state"] == expected_pty
        if not row["pty_enabled"]:
            outcomes_valid = outcomes_valid and (
                row["pty_result"].get("failure") == "No such file or directory")
    return 0 if outcomes_valid else 1


if __name__ == "__main__":
    raise SystemExit(main())
