#!/usr/bin/env python3
"""LavOS native hardware acceptance runner and resumable report tool."""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import pty
import re
import shlex
import select
import signal
import subprocess
import sys
import termios
import time
import tty
import uuid

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = ROOT / "docs/acceptance/hardware_acceptance_bundle.json"
DEFAULT_REPORT_ROOT = ROOT / "build/out/hardware-acceptance/reports"
DEFAULT_SESSION_ROOT = ROOT / "build/out/hardware-acceptance/sessions"
RESULT_STATES = {
    "PASS", "FAIL", "SKIPPED", "BLOCKED", "HARDWARE_PENDING",
    "USER_CONFIRMATION_REQUIRED", "NOT_APPLICABLE", "ABORTED",
}
PROTOCOL_STATES = RESULT_STATES | {"IN_PROGRESS"}
TEST_TARGETS = (
    "boot", "memory", "libc", "lcd", "keypad", "led", "rtc",
    "battery", "usb", "mmc", "lavvm", "pty", "timer", "stability",
)
TARGET_REQUIREMENTS = {
    "boot": ("HW-01", "S1-01"), "memory": ("HW-02", "S3-15"),
    "libc": ("HW-03", "LIBC-01"), "lcd": ("HW-04", "OPT-07"),
    "keypad": ("HW-06", "S1-08"), "led": ("HW-07", "S1-09"),
    "rtc": ("HW-08", "S1-10"), "battery": ("HW-09", "S1-11"),
    "usb": ("HW-10", "S1-05"), "mmc": ("HW-11", "S1-11"),
    "lavvm": ("HW-12", "S3-14"), "pty": ("HW-13", "S3-15"),
    "timer": ("HW-14", "S1-03"), "stability": ("HW-15", "S1-04"),
}
TARGET_RESULTS = {
	"boot": (("HW-01", "S1-01"),),
	"memory": (("HW-02", "S3-15"),),
	"libc": (("HW-03", "LIBC-01"),),
	"lcd": (("HW-04", "OPT-07"), ("HW-05", "OPT-07")),
	"keypad": (("HW-06", "S1-08"),),
	"led": (("HW-07", "S1-09"),),
	"rtc": (("HW-08", "S1-10"),),
	"battery": (("HW-09", "S1-11"),),
	"usb": (("HW-10", "S1-05"),),
	"mmc": (("HW-11", "S1-11"),),
	"lavvm": (("HW-12", "S3-14"),),
	"pty": (("HW-13", "S3-15"),),
	"timer": (("HW-14", "S1-03"),),
	"stability": (("HW-15", "S1-04"),),
}
RESULT_REQUIREMENTS = {identity: requirement
		       for rows in TARGET_RESULTS.values()
		       for identity, requirement in rows}


def expected_result_count(targets) -> int:
	return sum(len(TARGET_RESULTS[target]) for target in targets)


def target_passed(target: str, results: dict) -> bool:
	return all(results.get(identity, {}).get("state") == "PASS"
		   for identity, _requirement in TARGET_RESULTS[target])


class ProtocolError(ValueError):
    pass


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(65536), b""):
            digest.update(block)
    return digest.hexdigest()


def load_and_verify_manifest(manifest_path: Path, verify_hashes: bool = True) -> dict:
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    if data.get("schema") != "lavos-hardware-acceptance-bundle-v1":
        raise ValueError(f"unsupported manifest schema: {data.get('schema')!r}")
    profiles = data.get("profiles")
    if not isinstance(profiles, list) or not profiles:
        raise ValueError("manifest has no profiles")
    seen: set[str] = set()
    for profile in profiles:
        if not isinstance(profile, dict):
            raise ValueError("manifest profile entries must be objects")
        pid = profile.get("id", "")
        if not isinstance(pid, str) or not pid or pid in seen:
            raise ValueError(f"invalid or duplicate profile id: {pid!r}")
        seen.add(pid)
        applicable = profile.get("applicable_tests", [])
        if not isinstance(applicable, list) or any(not isinstance(test_id, str)
                                                   for test_id in applicable):
            raise ValueError(f"profile {pid} has malformed applicable_tests")
        artifacts = []
        artifact = profile.get("artifact")
        digest = profile.get("sha256")
        ready = profile.get("readiness") == "READY_FOR_RAM_BOOT"
        if ready or artifact is not None or digest is not None:
            artifacts.append(("primary", artifact, digest))
        auxiliary = profile.get("auxiliary_artifacts", [])
        if not isinstance(auxiliary, list):
            raise ValueError(f"profile {pid} auxiliary_artifacts must be a list")
        for index, row in enumerate(auxiliary):
            if not isinstance(row, dict):
                raise ValueError(f"profile {pid} auxiliary artifact {index} must be an object")
            artifacts.append((row.get("name") or f"auxiliary-{index}",
                              row.get("path"), row.get("sha256")))
        for label, artifact_path, artifact_digest in artifacts:
            if not artifact_path or not re.fullmatch(r"[0-9a-f]{64}", artifact_digest or ""):
                raise ValueError(
                    f"profile {pid} {label} artifact lacks a valid SHA-256"
                )
            relative = Path(artifact_path)
            if relative.is_absolute() or ".." in relative.parts:
                raise ValueError(
                    f"profile {pid} {label} artifact path must stay inside the repository"
                )
            path = (ROOT / relative).resolve()
            try:
                path.relative_to(ROOT.resolve())
            except ValueError as exc:
                raise ValueError(f"profile {pid} {label} artifact escapes the repository") from exc
            if verify_hashes:
                if not path.is_file():
                    raise ValueError(
                        f"declared profile {pid} {label} artifact is missing: {path}"
                    )
                actual = sha256_file(path)
                if actual != artifact_digest:
                    raise ValueError(
                        f"SHA-256 mismatch for {pid} {label}: "
                        f"expected {artifact_digest}, got {actual}"
                    )
    return data


def parse_lavtest_line(line: str) -> dict | None:
    """Parse one v2 record or the historical five-field record.

    Non-protocol serial noise returns None. A malformed line that claims the
    LAVTEST prefix raises ProtocolError so truncation cannot silently pass.
    """
    line = line.rstrip("\r\n")
    if not line.startswith("LAVTEST|"):
        return None
    fields = line.split("|")
    if len(fields) == 5:
        _, test_id, requirement, state, detail = fields
        if not test_id or not requirement or state not in RESULT_STATES:
            raise ProtocolError("malformed legacy LAVTEST record")
        return {
            "protocol": 1, "session_id": "legacy", "id": test_id,
            "requirement": requirement, "profile": "unknown",
            "artifact": "unknown", "phase": "complete", "state": state,
            "started_ms": None, "completed_ms": None, "result": detail,
            "measurements": "", "failure": "", "cleanup": "unknown",
            "validation": "unknown",
        }
    if len(fields) != 16 or fields[1] != "2":
        raise ProtocolError(f"malformed or unsupported LAVTEST record ({len(fields)} fields)")
    (_, _, session, test_id, requirement, profile, artifact, phase, state,
     started, completed, result, measurements, failure, cleanup, validation) = fields
    if not all((session, test_id, requirement, profile, artifact, phase, state, validation)):
        raise ProtocolError("required v2 field is empty")
    if phase not in ("start", "complete"):
        raise ProtocolError(f"unknown phase {phase!r}")
    if state not in PROTOCOL_STATES:
        raise ProtocolError(f"unknown LavTest state {state!r}")
    if phase == "start" and state != "IN_PROGRESS":
        raise ProtocolError("start record must use IN_PROGRESS")
    if phase == "complete" and state == "IN_PROGRESS":
        raise ProtocolError("completion record cannot use IN_PROGRESS")
    try:
        started_ms = int(started)
        completed_ms = int(completed)
    except ValueError as exc:
        raise ProtocolError("invalid record timestamp") from exc
    if started_ms < 0 or completed_ms < 0:
        raise ProtocolError("negative record timestamp")
    if phase == "complete" and completed_ms < started_ms:
        raise ProtocolError("completion precedes start")
    return {
        "protocol": 2, "session_id": session, "id": test_id,
        "requirement": requirement, "profile": profile,
        "artifact": artifact, "phase": phase, "state": state,
        "started_ms": started_ms, "completed_ms": completed_ms,
        "result": result, "measurements": measurements,
        "failure": failure, "cleanup": cleanup, "validation": validation,
    }


def parse_protocol_batch(lines: list[str], expected_session: str | None = None,
                         expected_profile: str | None = None,
                         expected_artifact: str | None = None) -> list[dict]:
    starts: dict[tuple[str, str], dict] = {}
    complete: dict[str, dict] = {}
    for line_number, line in enumerate(lines, 1):
        try:
            record = parse_lavtest_line(line)
        except ProtocolError as exc:
            raise ProtocolError(f"line {line_number}: {exc}") from exc
        if record is None or record["id"] == "SESSION":
            continue
        if expected_session and record["session_id"] != expected_session:
            raise ProtocolError(f"unexpected session {record['session_id']!r}")
        if expected_profile and record["profile"] != expected_profile:
            raise ProtocolError(f"unexpected profile {record['profile']!r}")
        if expected_artifact and record["artifact"] != expected_artifact:
            raise ProtocolError("device-reported artifact identity mismatch")
        if record["phase"] == "start":
            key = (record["session_id"], record["id"])
            if key in starts:
                raise ProtocolError(f"duplicate start for {record['id']}")
            starts[key] = record
        else:
            if record["id"] in complete:
                raise ProtocolError(f"duplicate completion for {record['id']}")
            key = (record["session_id"], record["id"])
            start = starts.get(key)
            if record["protocol"] == 2 and start is None:
                raise ProtocolError(f"completion without start for {record['id']}")
            if start and record["started_ms"] != start["started_ms"]:
                raise ProtocolError(f"start/completion timestamp mismatch for {record['id']}")
            complete[record["id"]] = record
    missing = set(starts) - {(r["session_id"], r["id"]) for r in complete.values()}
    if missing:
        raise ProtocolError("truncated result stream; missing completion for " +
                            ", ".join(test_id for _, test_id in sorted(missing)))
    return list(complete.values())


def write_session_reports(session_dir: Path, session_id: str, profile_id: str,
                          results: list[dict], serial_log: str = "",
                          events: list[dict] | None = None,
                          artifact_id: str | None = None,
                          remaining_requirements: list[str] | None = None) -> dict:
    session_dir.mkdir(parents=True, exist_ok=True)
    counts = {state: sum(row.get("state") == state for row in results)
              for state in sorted(RESULT_STATES)}
    report = {
        "schema": "lavos-lavtest-report-v2", "session_id": session_id,
        "profile_id": profile_id, "artifact_identity": artifact_id,
        "updated_utc": utc_now(), "total": len(results), "counts": counts,
        "applicable_tests": [r["id"] for r in results],
        "passed_tests": [r["id"] for r in results if r["state"] == "PASS"],
        "failed_tests": [r["id"] for r in results if r["state"] == "FAIL"],
        "skipped_tests": [r["id"] for r in results if r["state"] == "SKIPPED"],
        "blocked_tests": [r["id"] for r in results if r["state"] == "BLOCKED"],
        "pending_tests": [r["id"] for r in results if r["state"] in
                          ("HARDWARE_PENDING", "USER_CONFIRMATION_REQUIRED")],
        "results": results,
        "remaining_requirements": remaining_requirements or [],
    }
    (session_dir / "report.json").write_text(json.dumps(report, indent=2) + "\n",
                                              encoding="utf-8")
    md = [f"# LavTest report — `{session_id}`", "",
          f"- Profile: `{profile_id}`", f"- Artifact: `{artifact_id or 'unknown'}`",
          f"- Updated (UTC): `{report['updated_utc']}`", f"- Applicable tests: {len(results)}", "",
          "| Test | Requirement | State | Result | Measurements | Failure |",
          "|---|---|---|---|---|---|"]
    for row in results:
        safe = lambda value: str(value or "").replace("|", "/").replace("\n", " ")
        md.append("| `{}` | `{}` | `{}` | {} | {} | {} |".format(
            safe(row.get("id")), safe(row.get("requirement")), safe(row.get("state")),
            safe(row.get("result")), safe(row.get("measurements")), safe(row.get("failure"))))
    (session_dir / "report.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    fields = ["session_id", "id", "requirement", "profile", "artifact", "state",
              "started_ms", "completed_ms", "duration_ms", "result", "measurements",
              "failure", "cleanup", "validation", "user_confirmation"]
    with (session_dir / "measurements.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for row in results:
            values = {key: row.get(key, "") for key in fields}
            if row.get("started_ms") is not None and row.get("completed_ms") is not None:
                values["duration_ms"] = row["completed_ms"] - row["started_ms"]
            writer.writerow(values)
    (session_dir / "serial.log").write_text(serial_log, encoding="utf-8")
    with (session_dir / "events.jsonl").open("w", encoding="utf-8") as stream:
        for event in events or []:
            stream.write(json.dumps(event, sort_keys=True) + "\n")
    return report


def usb_gadget_present() -> bool:
    root = Path("/sys/bus/usb/devices")
    if not root.is_dir():
        return False
    for device in root.iterdir():
        try:
            if ((device / "idVendor").read_text().strip().lower() == "0525" and
                    (device / "idProduct").read_text().strip().lower() == "a4a6"):
                return True
        except OSError:
            continue
    return False


class SerialBridge:
    """Automation-friendly adapter around the existing LavFlash USB bridge."""
    PROMPT = b"lavos# "

    def __init__(self, bridge: Path, timeout: float = 30.0,
                 require_usb_device: bool = False):
        self.bridge = bridge
        self.timeout = timeout
        self.require_usb_device = require_usb_device
        self.master = None
        self.slave = None
        self.proc = None
        self.output = bytearray()
        self.error = bytearray()
        self.saved_termios = None

    def __enter__(self):
        if not self.bridge.is_file():
            raise FileNotFoundError(f"USB serial bridge missing: {self.bridge}")
        self.master, self.slave = pty.openpty()
        self.proc = subprocess.Popen([str(self.bridge), "--trace"], stdin=self.slave,
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                     close_fds=True)
        os.close(self.slave)
        self.slave = None
        if self.proc.stdout is None or self.proc.stderr is None:
            raise RuntimeError("USB bridge did not expose output pipes")
        # The bridge uses a tty for its stdin transport; keep host writes raw.
        self.saved_termios = termios.tcgetattr(self.master)
        tty.setraw(self.master, termios.TCSANOW)
        return self

    def _collect(self, timeout: float) -> bytes:
        if self.proc is None or self.master is None:
            raise RuntimeError("USB bridge is not active")
        if self.require_usb_device and not usb_gadget_present():
            raise ConnectionError("native USB serial gadget disconnected")
        deadline = time.monotonic() + timeout
        selector = select.poll()
        selector.register(self.proc.stdout.fileno(), select.POLLIN | select.POLLHUP)
        selector.register(self.proc.stderr.fileno(), select.POLLIN | select.POLLHUP)
        result = bytearray()
        while time.monotonic() < deadline:
            if self.proc.poll() is not None:
                raise ConnectionError(f"USB bridge exited with {self.proc.returncode}")
            events = selector.poll(max(1, int((deadline - time.monotonic()) * 1000)))
            if self.require_usb_device and not usb_gadget_present():
                raise ConnectionError("native USB serial gadget disconnected")
            if not events:
                return bytes(result)
            for fd, flags in events:
                try:
                    chunk = os.read(fd, 8192)
                except OSError:
                    chunk = b""
                if not chunk:
                    if flags & (select.POLLHUP | select.POLLERR):
                        raise ConnectionError("USB serial bridge output disconnected")
                    continue
                if fd == self.proc.stdout.fileno():
                    self.output.extend(chunk)
                    result.extend(chunk)
                else:
                    self.error.extend(chunk)
            if result:
                return bytes(result)
        return bytes(result)

    def wait_prompt(self, timeout: float | None = None) -> bytes:
        deadline = time.monotonic() + (self.timeout if timeout is None else timeout)
        collected = bytearray()
        initial = len(self.output)
        while time.monotonic() < deadline:
            chunk = self._collect(min(0.25, deadline - time.monotonic()))
            collected.extend(chunk)
            if self.PROMPT in self.output[initial:]:
                return bytes(collected)
        raise TimeoutError("timed out waiting for LavOS shell prompt")

    def command(self, command: str, timeout: float | None = None) -> bytes:
        if self.master is None:
            raise RuntimeError("USB bridge is not active")
        if self.proc is None or self.proc.poll() is not None:
            code = None if self.proc is None else self.proc.returncode
            raise ConnectionError(f"USB bridge exited with {code}")
        start = len(self.output)
        try:
            os.write(self.master, command.encode("ascii") + b"\r")
        except OSError as exc:
            raise ConnectionError(f"USB serial bridge input disconnected: {exc}") from exc
        deadline = time.monotonic() + (self.timeout if timeout is None else timeout)
        while time.monotonic() < deadline:
            self._collect(min(0.25, deadline - time.monotonic()))
            segment = bytes(self.output[start:])
            if self.PROMPT in segment:
                return segment
        raise TimeoutError(f"LavTest command timed out: {command}")

    def __exit__(self, exc_type, exc, tb):
        if self.saved_termios is not None and self.master is not None:
            termios.tcsetattr(self.master, termios.TCSANOW, self.saved_termios)
        if self.master is not None:
            os.close(self.master)
        if self.proc is not None:
            if self.proc.poll() is None:
                self.proc.send_signal(signal.SIGINT)
                try:
                    self.proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    self.proc.kill(); self.proc.wait()
            if self.proc.stdout is not None:
                self.proc.stdout.close()
            if self.proc.stderr is not None:
                self.proc.stderr.close()
        return False


def load_session(path: Path) -> dict:
    if not path.is_file():
        raise FileNotFoundError(f"session not found: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("schema") != "lavos-lavtest-session-v1":
        raise ValueError("unsupported session schema")
    if not isinstance(data.get("session_id"), str) or not re.fullmatch(
            r"[A-Za-z0-9_-]{1,31}", data["session_id"]):
        raise ValueError("session has an invalid session id")
    if not isinstance(data.get("results"), dict) or not isinstance(data.get("events"), list):
        raise ValueError("session results or event log is malformed")
    data.setdefault("requested_targets", [])
    if (not isinstance(data["requested_targets"], list) or
            any(not isinstance(target, str) for target in data["requested_targets"])):
        raise ValueError("session requested_targets is malformed")
    data.setdefault("current_test", None)
    data.setdefault("current_test_started_utc", None)
    if data["current_test"] is not None and not isinstance(data["current_test"], str):
        raise ValueError("session current_test is malformed")
    if (data["current_test_started_utc"] is not None and
            not isinstance(data["current_test_started_utc"], str)):
        raise ValueError("session current_test_started_utc is malformed")
    for test_id, record in data["results"].items():
        if not isinstance(record, dict) or record.get("id") != test_id or record.get("state") not in RESULT_STATES:
            raise ValueError(f"session result {test_id!r} is malformed")
    return data


def save_session(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temp.replace(path)


def _profile(manifest: dict, profile_id: str) -> dict:
    for item in manifest["profiles"]:
        if item["id"] == profile_id:
            return item
    raise ValueError(f"unknown acceptance profile: {profile_id}")


def _new_session(profile: dict, session_id: str) -> dict:
    return {
        "schema": "lavos-lavtest-session-v1", "session_id": session_id,
        "profile_id": profile["id"], "artifact": profile["artifact"],
        "artifact_sha256": profile["sha256"], "created_utc": utc_now(),
        "updated_utc": utc_now(), "status": "READY", "results": {},
        "events": [], "serial_log": "", "requested_targets": [], "current_test": None,
        "current_test_started_utc": None,
    }


def _resolve_confirmation(record: dict) -> dict:
    if record.get("state") != "USER_CONFIRMATION_REQUIRED":
        return record
    question = record.get("result") or f"Confirm {record['id']}"
    try:
        answer = input(f"{question} — observed correctly? [y/N] ").strip().lower()
    except EOFError:
        answer = ""
    record["user_confirmation"] = {"answer": answer, "utc": utc_now()}
    if answer in ("y", "yes"):
        record["state"] = "PASS"
        record["validation"] += "+user_confirmed"
    elif answer in ("n", "no"):
        record["state"] = "FAIL"
        record["failure"] = record.get("failure") or "user reported observation failed"
    return record


def _boot_ram(profile: dict, session: dict, session_dir: Path, timeout: float) -> subprocess.Popen:
    if profile.get("destructive") or profile.get("approval_required"):
        raise ValueError("RAM boot runner rejects destructive or approval-gated profiles")
    build_dir = ROOT / profile["artifact"]
    for _ in range(4):
        build_dir = build_dir.parent
    command = [sys.executable, str(ROOT / "tools/mt6261/lavos_boot.py"),
               "--build-dir", str(build_dir), "--observe-seconds", str(timeout),
               "--wait-for-gadget", "boot"]
    log_path = session_dir / "boot.log"
    log = log_path.open("w", encoding="utf-8")
    try:
        proc = subprocess.Popen(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                                text=True)
    finally:
        log.close()
    session["boot_command"] = command
    session["boot_log"] = str(log_path.relative_to(ROOT))
    session["events"].append({"time_utc": utc_now(), "event": "ram_boot_started"})
    return proc


def run_acceptance(profile_id: str, targets: list[str], manifest_path: Path,
                   bridge_path: Path, session_id: str | None = None,
                   session_path: Path | None = None, boot: bool = False,
                   timeout: float = 30.0, resume: bool = False,
                   confirmations: bool = True) -> tuple[dict, int]:
    manifest = load_and_verify_manifest(manifest_path, verify_hashes=True)
    profile = _profile(manifest, profile_id)
    if profile.get("readiness") != "READY_FOR_RAM_BOOT":
        raise ValueError(f"profile {profile_id} is not ready for RAM boot")
    sid = session_id or uuid.uuid4().hex[:8]
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,31}", sid):
        raise ValueError("session id must use 1–31 letters, digits, '_' or '-'")
    path = session_path or DEFAULT_SESSION_ROOT / sid / "session.json"
    if resume:
        session = load_session(path)
        if session["session_id"] != sid:
            raise ValueError("resume session id does not match saved session")
        if session["profile_id"] != profile_id or session["artifact_sha256"] != profile["sha256"]:
            raise ValueError("resume profile/artifact does not match saved session")
        # Retain the failed attempt in events, but don't turn its stale error
        # into a failure row if this resumed attempt completes.
        session.pop("failure", None)
    else:
        if path.exists():
            raise FileExistsError(f"session already exists; use resume: {path}")
        session = _new_session(profile, sid)
    session_dir = path.parent
    session_dir.mkdir(parents=True, exist_ok=True)
    events = session.setdefault("events", [])
    serial_parts = [session.get("serial_log", "")]
    if not targets:
        targets = list(TEST_TARGETS)
    if len(set(targets)) != len(targets):
        raise ValueError("test target list contains duplicates")
    for target in targets:
        if target not in TEST_TARGETS:
            raise ValueError(f"unknown test target: {target}")
    applicable = set(profile.get("applicable_tests", []))
    if applicable:
        not_applicable = [target for target in targets
                          if TARGET_REQUIREMENTS[target][0] not in applicable]
        if not_applicable:
            raise ValueError("tests are not applicable to profile " + profile_id + ": " +
                             ", ".join(not_applicable))
        targets = [target for target in targets
                   if TARGET_REQUIREMENTS[target][0] in applicable]
    if resume:
        saved_targets = session.get("requested_targets", [])
        if saved_targets:
            if any(target not in TEST_TARGETS for target in saved_targets):
                raise ValueError("saved session contains an unknown requested target")
            if applicable and any(TARGET_REQUIREMENTS[target][0] not in applicable
                                  for target in saved_targets):
                raise ValueError("saved requested targets do not apply to the selected profile")
            targets = list(saved_targets)
        else:
            session["requested_targets"] = list(targets)
    else:
        session["requested_targets"] = list(targets)
    session["updated_utc"] = utc_now()
    save_session(path, session)
    if resume:
        targets = [target for target in targets
                   if not target_passed(target, session.get("results", {}))]
    if not targets:
        session["status"] = "COMPLETE"
        session["current_test"] = None
        session["current_test_started_utc"] = None
        session["updated_utc"] = utc_now()
        save_session(path, session)
        rows = list(session["results"].values())
        report = write_session_reports(
            DEFAULT_REPORT_ROOT / sid, sid, profile_id, rows,
            session.get("serial_log", ""), events, profile["sha256"],
            remaining_requirements=[row["requirement"] for row in rows
                                    if row["state"] != "PASS"],
        )
        return report, 0 if rows and all(row["state"] == "PASS" for row in rows) else 1
    boot_proc = None
    try:
        if boot:
            boot_proc = _boot_ram(profile, session, session_dir, timeout=max(timeout, 300.0))
            deadline = time.monotonic() + max(timeout, 300.0)
            while not usb_gadget_present() and time.monotonic() < deadline:
                if boot_proc.poll() is not None:
                    raise RuntimeError(f"RAM loader exited before Linux gadget appeared ({boot_proc.returncode})")
                time.sleep(0.25)
            if not usb_gadget_present():
                raise TimeoutError("Linux USB gadget did not enumerate after RAM boot")
        with SerialBridge(bridge_path, timeout=timeout, require_usb_device=True) as bridge:
            try:
                bridge.wait_prompt(timeout=min(timeout, 15.0))
            except TimeoutError:
                bridge.command("help", timeout=timeout)
            for target in targets:
                command = (f"exec /bin/lavtest run {target} -s {sid} "
                           f"-p {profile_id} -a {profile['sha256']}")
                if len(command) > 126:
                    raise ValueError("native command exceeds LavSH input limit")
                session["current_test"] = target
                session["current_test_started_utc"] = utc_now()
                session["status"] = "RUNNING"
                session["updated_utc"] = utc_now()
                save_session(path, session)
                output_start = len(bridge.output)
                response_received = False
                try:
                    response = bridge.command(command, timeout=timeout)
                    serial_parts.append(response.decode("utf-8", errors="replace"))
                    response_received = True
                    records = parse_protocol_batch(
                        response.decode("utf-8", errors="replace").splitlines(),
                        expected_session=sid, expected_profile=profile_id,
                        expected_artifact=profile["sha256"],
                    )
                    expected_results = set(TARGET_RESULTS[target])
                    actual_results = {(record["id"], record["requirement"])
                                      for record in records}
                    if actual_results != expected_results:
                        raise ProtocolError(
                            f"{target} returned unexpected result identities; expected "
                            f"{sorted(expected_results)}, got {sorted(actual_results)}"
                        )
                    for record in records:
                        old = session["results"].get(record["id"])
                        if old and old.get("state") == "PASS":
                            if record.get("state") != "PASS":
                                raise ProtocolError(
                                    f"previously accepted {record['id']} now reports "
                                    f"{record.get('state')}; preserving accepted evidence"
                                )
                            events.append({"time_utc": utc_now(),
                                           "event": "duplicate_pass_preserved",
                                           "test_id": record["id"],
                                           "target": target})
                            continue
                        session["results"][record["id"]] = record
                        session["status"] = "RUNNING"
                        session["serial_log"] = "".join(serial_parts)
                        session["updated_utc"] = utc_now()
                        save_session(path, session)
                        if confirmations:
                            record = _resolve_confirmation(record)
                        session["results"][record["id"]] = record
                        session["current_test"] = None
                        session["current_test_started_utc"] = None
                        session["updated_utc"] = utc_now()
                        save_session(path, session)
                    session["status"] = "RUNNING"
                    session["serial_log"] = "".join(serial_parts)
                    session["updated_utc"] = utc_now()
                    events.append({"time_utc": utc_now(), "event": "test_command_complete",
                                   "target": target, "result_count": len(records),
                                   "states": {record["id"]: record["state"]
                                              for record in records}})
                    save_session(path, session)
                except (TimeoutError, ConnectionError, ProtocolError) as exc:
                    if not response_received:
                        serial_parts.append(bytes(bridge.output[output_start:]).decode(
                            "utf-8", errors="replace"))
                    events.append({"time_utc": utc_now(), "event": "test_command_failure",
                                   "target": target, "reason": str(exc)})
                    session["status"] = "INTERRUPTED"
                    session["current_test"] = None
                    session["current_test_started_utc"] = None
                    session["serial_log"] = "".join(serial_parts)
                    session["updated_utc"] = utc_now()
                    save_session(path, session)
                    raise
    except KeyboardInterrupt:
        events.append({"time_utc": utc_now(), "event": "session_aborted",
                       "reason": "operator interrupted the LavTest runner"})
        session["status"] = "ABORTED"
        session["failure"] = "operator interrupted the LavTest runner"
    except (EOFError, OSError, RuntimeError, TimeoutError, ValueError, ProtocolError) as exc:
        events.append({"time_utc": utc_now(), "event": "session_blocked", "reason": str(exc)})
        session["status"] = "BLOCKED" if not session["results"] else "INTERRUPTED"
        session["failure"] = str(exc)
    finally:
        session["current_test"] = None
        session["current_test_started_utc"] = None
        if boot_proc is not None and boot_proc.poll() is None:
            boot_proc.terminate()
            try:
                boot_proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                boot_proc.kill(); boot_proc.wait()
    session["serial_log"] = "".join(serial_parts)
    session["updated_utc"] = utc_now()
    if session["status"] not in ("BLOCKED", "INTERRUPTED", "ABORTED"):
        session["status"] = "COMPLETE"
    save_session(path, session)
    result_rows = list(session["results"].values())
    if session.get("failure") and not any(row.get("id") == "HOST-RUNNER" for row in result_rows):
        result_rows.append({
            "id": "HOST-RUNNER", "requirement": "LAVTEST-HOST-01",
            "profile": profile_id, "artifact": profile["sha256"],
            "state": "BLOCKED", "result": "host orchestration did not complete",
            "measurements": "", "failure": session["failure"],
            "cleanup": "serial bridge and RAM boot process closed",
            "validation": "host", "started_ms": 0, "completed_ms": 0,
        })
    report = write_session_reports(
        DEFAULT_REPORT_ROOT / sid, sid, profile_id, result_rows,
        session["serial_log"], events, profile["sha256"],
        remaining_requirements=[r for row in result_rows if row["state"] != "PASS"
                                for r in [row["requirement"]]],
    )
    session["report_dir"] = str((DEFAULT_REPORT_ROOT / sid).relative_to(ROOT))
    save_session(path, session)
    print(f"session: {path}")
    print(f"report: {DEFAULT_REPORT_ROOT / sid}")
    all_passed = bool(result_rows) and all(row["state"] == "PASS" for row in result_rows)
    return report, 0 if session["status"] == "COMPLETE" and all_passed else 1


def parse_log(log_path: Path, session_id: str, profile_id: str) -> tuple[list[dict], list[str]]:
    raw = log_path.read_text(encoding="utf-8", errors="replace")
    records = []
    issues = []
    for number, line in enumerate(raw.splitlines(), 1):
        try:
            record = parse_lavtest_line(line)
        except ProtocolError as exc:
            issues.append(f"line {number}: {exc}")
            continue
        if record and record["phase"] == "complete" and record["id"] != "SESSION":
            records.append(record)
    try:
        parse_protocol_batch(raw.splitlines())
    except ProtocolError as exc:
        issues.append(str(exc))
    return records, issues


def import_reviewed_evidence(report_path: Path, manifest_path: Path,
                             mapping_path: Path, output_path: Path) -> dict:
    """Create a conservative requirement-mapped review packet from one report.

    This importer never changes canonical backlog state. It validates the
    reviewed profile/artifact identity and protocol records, then marks each
    mapping as review-required because one diagnostic cannot accept an entire
    canonical requirement on its own.
    """
    report_path = report_path.resolve(strict=True)
    try:
        report_path.relative_to(ROOT.resolve())
    except ValueError as exc:
        raise ValueError("report must be a repository-local LavTest report") from exc
    report = json.loads(report_path.read_text(encoding="utf-8"))
    if report.get("schema") != "lavos-lavtest-report-v2":
        raise ValueError("unsupported LavTest report schema")
    session_id = report.get("session_id")
    profile_id = report.get("profile_id")
    artifact_id = report.get("artifact_identity")
    if not isinstance(session_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,31}", session_id):
        raise ValueError("report has invalid session identity")
    manifest = load_and_verify_manifest(manifest_path, verify_hashes=True)
    profile = _profile(manifest, profile_id)
    if artifact_id != profile.get("sha256"):
        raise ValueError("report artifact identity differs from reviewed profile")
    mapping = json.loads(mapping_path.read_text(encoding="utf-8"))
    if mapping.get("schema") != "lavos-lavtest-requirement-map-v1":
        raise ValueError("unsupported LavTest requirement map schema")
    ledgers = [
        json.loads((ROOT / "docs/STAGE0_3_BACKLOG.json").read_text(encoding="utf-8")),
        json.loads((ROOT / "docs/optimization/OPTIMIZATION_BACKLOG.json").read_text(encoding="utf-8")),
    ]
    canonical = {}
    for ledger in ledgers:
        for row in ledger.get("items", []):
            key = row.get("id")
            if key:
                canonical[key] = row.get("state", row.get("status", "UNKNOWN"))
    rows = report.get("results")
    if not isinstance(rows, list):
        raise ValueError("report result list is missing")
    records = {}
    for row in rows:
        test_id = row.get("id") if isinstance(row, dict) else None
        if not test_id or test_id in records:
            raise ValueError("report has malformed or duplicate test result")
        records[test_id] = row
    map_rows = mapping.get("tests")
    if not isinstance(map_rows, list):
        raise ValueError("requirement map has no test list")
    seen = set()
    mapped = []
    for item in map_rows:
        if not isinstance(item, dict):
            raise ValueError("requirement map entries must be objects")
        test_id = item.get("test_id")
        if not isinstance(test_id, str) or test_id in seen:
            raise ValueError("requirement map has an invalid or duplicate test id")
        seen.add(test_id)
        requirement_ids = item.get("canonical_requirement_ids")
        conditions = item.get("requirement_specific_conditions")
        if (not isinstance(requirement_ids, list) or not requirement_ids or
                any(req not in canonical for req in requirement_ids)):
            raise ValueError(f"{test_id} maps to an unknown canonical requirement")
        if not isinstance(conditions, list) or not conditions:
            raise ValueError(f"{test_id} lacks requirement-specific acceptance conditions")
        record = records.get(test_id)
        if record is None:
            status = "MISSING_RESULT"
            state = "ABORTED"
            validation = "unknown"
            measurements = ""
            result = "no diagnostic record in report"
        else:
            state = record.get("state", "FAIL")
            validation = record.get("validation", "unknown")
            measurements = record.get("measurements", "")
            result = record.get("result", "")
            if record.get("requirement") != item.get("lavtest_requirement_id"):
                raise ValueError(f"{test_id} diagnostic requirement identity mismatch")
            status = "CANDIDATE_FOR_REVIEW" if state == "PASS" else state
        mapped.append({
            "test_id": test_id,
            "diagnostic_requirement_id": item["lavtest_requirement_id"],
            "canonical_requirement_ids": [
                {"id": req, "current_ledger_state": canonical[req]}
                for req in requirement_ids
            ],
            "result_state": state,
            "validation_level": validation,
            "profile_id": profile_id,
            "artifact_sha256": artifact_id,
            "result": result,
            "measurements": measurements,
            "requirement_specific_conditions": conditions,
            "condition_review": "REVIEW_REQUIRED",
            "import_status": status,
            "automatic_requirement_state_change": False,
            "review_required": True,
        })
    protocol_validated = bool(rows) and all(row.get("protocol") == 2 for row in rows)
    packet = {
        "schema": "lavos-reviewed-evidence-import-v1",
        "session_id": session_id,
        "profile_id": profile_id,
        "artifact_sha256": artifact_id,
        "source_report": str(report_path.relative_to(ROOT.resolve())),
        "source_report_sha256": sha256_file(report_path),
        "protocol_v2_result_records": protocol_validated,
        "mapped_requirement_count": sum(len(row["canonical_requirement_ids"]) for row in mapped),
        "review_status": "REVIEW_REQUIRED",
        "canonical_ledgers_modified": False,
        "results": mapped,
    }
    output_path = output_path.resolve()
    try:
        output_path.relative_to(ROOT.resolve())
    except ValueError as exc:
        raise ValueError("evidence import output must remain inside the repository") from exc
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(packet, indent=2) + "\n", encoding="utf-8")
    return packet


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("list", help="list acceptance profiles")
    verify = sub.add_parser("verify", help="verify manifest and ready artifact hashes")
    verify.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    run = sub.add_parser("run", help="run selected native diagnostics automatically")
    run.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    run.add_argument("--profile", default="HW-A")
    run.add_argument("--tests", default="all", help="comma-separated targets or all")
    run.add_argument("--bridge", type=Path,
                     default=ROOT / "build/out/mt6261-usb-serial/host-tools/usb_serial_terminal")
    run.add_argument("--session-id")
    run.add_argument("--session", type=Path)
    run.add_argument("--boot", action="store_true", help="perform a RAM-only boot of the selected reviewed artifact")
    run.add_argument("--timeout", type=float, default=30.0)
    resume = sub.add_parser("resume", help="resume incomplete tests from a saved session")
    resume.add_argument("session", type=Path)
    resume.add_argument("--tests", default="all")
    resume.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    resume.add_argument("--bridge", type=Path,
                        default=ROOT / "build/out/mt6261-usb-serial/host-tools/usb_serial_terminal")
    resume.add_argument("--timeout", type=float, default=30.0)
    parse = sub.add_parser("parse-log", help="strictly parse an existing serial transcript")
    parse.add_argument("log", type=Path)
    parse.add_argument("--session-id", default="offline")
    parse.add_argument("--profile", default="HW-A")
    evidence = sub.add_parser("import-evidence",
                              help="map a report to canonical requirements for review")
    evidence.add_argument("report", type=Path)
    evidence.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    evidence.add_argument("--mapping", type=Path,
                          default=ROOT / "docs/acceptance/lavtest_requirement_map.json")
    evidence.add_argument("--output", type=Path,
                          help="review packet path (default: build/out/hardware-acceptance/evidence-imports/<session>.json)")
    abort = sub.add_parser("abort", help="mark a saved, inactive session aborted")
    abort.add_argument("session", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command in (None, "list"):
            data = load_and_verify_manifest(DEFAULT_MANIFEST, verify_hashes=True)
            for profile in data["profiles"]:
                print(f"{profile['id']:14s} {profile['readiness']:30s} {profile['purpose']}")
            return 0
        if args.command == "verify":
            data = load_and_verify_manifest(args.manifest, verify_hashes=True)
            print(f"OK: {len(data['profiles'])} profiles; all declared artifact hashes match; unready profiles remain gated")
            return 0
        if args.command in ("run", "resume"):
            if args.command == "run":
                profile_id = args.profile
                sid = args.session_id
                session_path = args.session
                boot = args.boot
                test_text = args.tests
            else:
                saved = load_session(args.session)
                profile_id = saved["profile_id"]
                sid = saved["session_id"]
                session_path = args.session
                boot = False
                test_text = args.tests
            targets = list(TEST_TARGETS) if test_text == "all" else test_text.split(",")
            _, rc = run_acceptance(profile_id, targets, args.manifest, args.bridge,
                                   session_id=sid, session_path=session_path, boot=boot,
                                   timeout=args.timeout, resume=args.command == "resume")
            return rc
        if args.command == "parse-log":
            records, issues = parse_log(args.log, args.session_id, args.profile)
            output_dir = DEFAULT_REPORT_ROOT / args.session_id
            report = write_session_reports(output_dir, args.session_id, args.profile,
                                           records, args.log.read_text(errors="replace"),
                                           [{"event": "offline_parse", "issues": issues}])
            print(f"wrote {report['total']} records to {output_dir}")
            if issues:
                print("protocol issues:")
                for issue in issues:
                    print(" - " + issue)
                return 1
            return 0
        if args.command == "import-evidence":
            source = json.loads(args.report.read_text(encoding="utf-8"))
            session_id = source.get("session_id")
            if not isinstance(session_id, str) or not re.fullmatch(
                    r"[A-Za-z0-9_-]{1,31}", session_id):
                raise ValueError("report has invalid session identity")
            output = args.output or (
                ROOT / "build/out/hardware-acceptance/evidence-imports" /
                (session_id + ".json"))
            packet = import_reviewed_evidence(args.report, args.manifest,
                                              args.mapping, output)
            print(f"mapped {packet['mapped_requirement_count']} requirement references for review")
            print(f"review packet: {output}")
            print("canonical ledgers changed: no")
            return 0
        if args.command == "abort":
            session = load_session(args.session)
            if session.get("status") == "COMPLETE":
                raise ValueError("completed session cannot be aborted")
            session["status"] = "ABORTED"
            session.setdefault("events", []).append({
                "time_utc": utc_now(), "event": "session_aborted",
                "reason": "operator aborted saved session",
            })
            session["updated_utc"] = utc_now()
            save_session(args.session, session)
            profile = session["profile_id"]
            rows = list(session.get("results", {}).values())
            rows.append({"id": "SESSION", "requirement": "LAVTEST-HOST-01",
                         "profile": profile, "artifact": session["artifact_sha256"],
                         "state": "ABORTED", "result": "operator aborted saved session",
                         "measurements": "", "failure": "", "cleanup": "no active process",
                         "validation": "host", "started_ms": 0, "completed_ms": 0})
            write_session_reports(DEFAULT_REPORT_ROOT / session["session_id"],
                                  session["session_id"], profile, rows,
                                  session.get("serial_log", ""), session["events"],
                                  session.get("artifact_sha256"))
            print(f"session aborted: {args.session}")
            return 0
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"lavtest: {exc}", file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
