"""Curses interface. Boot and USB protocols remain in audited project tools."""

from __future__ import annotations

from datetime import datetime, timezone
import curses
import json
import os
from pathlib import Path
import pty
import queue
import re
import signal
import select
import subprocess
import sys
import termios
import threading
import time
import tty
import uuid

from .core import (
    MTK_DUMP,
    MTK_PAYLOAD,
    NOR_CAPACITY,
    NOR_SLOT_START,
    PERSISTENT_GFH_DEFAULT,
    ROOT,
    backup_root,
    discover_images,
    inspect_persistent_gfh,
    resolve_default_persistent_gfh,
    resolve_manifest_artifact,
    session_root,
    sha256,
    state_for_devices,
    usb_devices,
)

VIEWS = ("Dashboard", "Device", "Images", "RAM Boot", "Console", "Display",
         "Diagnostics", "History", "Settings", "Hardware Acceptance")


def acceptance_result_total(targets: list[str]) -> int:
	"""Count native result IDs; the LCD target emits correctness and performance."""
	return sum(2 if target == "lcd" else 1 for target in targets)


class LavFlash:
    def __init__(self, screen: curses.window, out_root: Path,
                 persistent_gfh: Path | None = None):
        self.screen = screen
        self.out_root = out_root
        self._explicit_persistent_gfh = persistent_gfh
        self.persistent_gfh = (
            persistent_gfh if persistent_gfh is not None
            else resolve_default_persistent_gfh(out_root)
        )
        self.images = discover_images(out_root)
        self.valid_images = [item for item in self.images if item.valid]
        self.selected: int | None = None
        self.view = 0
        self.messages: list[str] = []
        self.state = state_for_devices(usb_devices())
        self.operation = "Idle"
        self.boot_thread: threading.Thread | None = None
        self.events: queue.Queue[tuple[str, object]] = queue.Queue()
        self.session: Path | None = None
        self.boot_started: float | None = None
        self.boot_outcome = "No LavFlash boot session in this run"
        self.transfer_text = "No transfer active"
        self.transfer_started: float | None = None
        self.transfer_last: tuple[int, float] | None = None
        self.brom_version: str | None = None
        self.hardware_id: str | None = None
        self.software_id: str | None = None
        self.refresh_at = 0.0
        self.history = self._history()
        curses.curs_set(0)
        self.screen.keypad(True)
        self.screen.timeout(100)
        self._colors()

    def _colors(self) -> None:
        if not curses.has_colors():
            return
        curses.start_color()
        curses.use_default_colors()
        curses.init_pair(1, curses.COLOR_WHITE, -1)
        curses.init_pair(2, curses.COLOR_GREEN, -1)
        curses.init_pair(3, curses.COLOR_YELLOW, -1)
        curses.init_pair(4, curses.COLOR_RED, -1)

    def _history(self) -> list[Path]:
        root = session_root()
        if not root.is_dir():
            return []
        return sorted((p for p in root.iterdir() if p.is_dir()), reverse=True)[:30]

    def _safe_add(self, y: int, x: int, text: str, attr: int = 0) -> None:
        h, w = self.screen.getmaxyx()
        if y < 0 or y >= h or x >= w:
            return
        try:
            self.screen.addnstr(y, max(0, x), text, max(0, w - max(0, x) - 1), attr)
        except curses.error:
            pass

    def _line(self, y: int) -> None:
        _, w = self.screen.getmaxyx()
        self._safe_add(y, 0, "─" * max(0, w - 1), curses.A_DIM)

    def _draw(self) -> None:
        self.screen.erase()
        h, w = self.screen.getmaxyx()
        self._safe_add(0, 1, "LAVFLASH  /  MT6261 RAM DEVELOPMENT", curses.A_BOLD)
        self._safe_add(1, 1, f"{VIEWS[self.view].upper()}    {self.operation}", curses.A_DIM)
        self._line(2)
        body_bottom = max(4, h - 2)
        if w < 62 or h < 16:
            self._safe_add(4, 1, "Terminal too small; resize to at least 62 x 16.", curses.A_BOLD)
        else:
            self._draw_view(body_bottom)
        self._line(h - 2)
        self._safe_add(h - 1, 1, "1–9 views  0 acceptance  ↑↓ image  B RAM boot  C console  F flash NOR  R backup  Q quit", curses.A_DIM)
        self.screen.refresh()

    def _draw_view(self, bottom: int) -> None:
        if self.view == 0:
            self._safe_add(4, 2, "DEVICE", curses.A_BOLD)
            self._safe_add(5, 2, self.state)
            self._safe_add(7, 2, "SELECTED IMAGE", curses.A_BOLD)
            if self.valid_images and self.selected is not None:
                img = self.valid_images[min(self.selected, len(self.valid_images) - 1)]
                self._safe_add(8, 2, f"{img.build_dir.name}  {img.image_size:,} bytes")
                self._safe_add(9, 2, f"SHA-256 {img.image_sha256}", curses.A_DIM)
            else:
                reason = "No fully audited image found under build/out." if not self.valid_images else "No image selected; open Images and choose one."
                self._safe_add(8, 2, reason, curses.color_pair(4))
            self._safe_add(11, 2, "LAST OUTCOME", curses.A_BOLD)
            self._safe_add(12, 2, self.boot_outcome)
            self._safe_add(14, 2, f"Session root: {session_root()}", curses.A_DIM)
        elif self.view == 1:
            self._safe_add(4, 2, "USB ENUMERATION (not handshake evidence)", curses.A_BOLD)
            devices = usb_devices()
            if not devices:
                self._safe_add(6, 2, "No supported USB identity is currently enumerated.")
            for i, (identity, description) in enumerate(devices):
                self._safe_add(6 + i * 2, 2, identity, curses.A_BOLD)
                self._safe_add(7 + i * 2, 4, description)
            self._safe_add(13, 2, "BootROM ID and hardware ID appear only after loader handshake.", curses.A_DIM)
            self._safe_add(14, 2, "Linux execution requires serial interaction or another independent marker.", curses.A_DIM)
            if self.brom_version:
                self._safe_add(16, 2, f"BootROM version: {self.brom_version}")
            if self.hardware_id:
                self._safe_add(17, 2, f"HW {self.hardware_id}   SW {self.software_id or 'unknown'}")
        elif self.view == 2:
            self._safe_add(4, 2, "AUDITED BUILD OUTPUTS", curses.A_BOLD)
            visible = max(0, bottom - 7)
            selected_record = (self.valid_images[min(self.selected, len(self.valid_images) - 1)]
                               if self.valid_images and self.selected is not None else None)
            selected_row = self.images.index(selected_record) if selected_record in self.images else 0
            offset = max(0, min(selected_row - visible // 2,
                                max(0, len(self.images) - visible)))
            rows = self.images[offset:offset + visible]
            if not rows:
                self._safe_add(6, 2, "No kernel Image artifacts found.")
            for idx, image in enumerate(rows):
                marker = " "
                attr = curses.A_NORMAL
                if image.valid:
                    valid_index = self.valid_images.index(image)
                    if self.selected is not None and valid_index == self.selected:
                        marker, attr = ">", curses.A_REVERSE
                    else:
                        marker = " "
                else:
                    marker, attr = "!", curses.color_pair(4)
                self._safe_add(6 + idx, 2, f"{marker} {image.build_dir.name}  {image.image_size:,} B  {image.reason}", attr)
            if self.valid_images and self.selected is not None:
                img = self.valid_images[min(self.selected, len(self.valid_images) - 1)]
                self._safe_add(bottom - 4, 2, f"Image SHA-256: {img.image_sha256}", curses.A_DIM)
                self._safe_add(bottom - 3, 2, f"package {img.package_size:,} B   SYSRAM {img.stage_size:,} B   features: {', '.join(img.features) or 'none detected'}", curses.A_DIM)
                self._safe_add(bottom - 2, 2, f"purpose/build directory: {img.purpose}", curses.A_DIM)
        elif self.view == 3:
            self._safe_add(4, 2, "RAM-ONLY LOADER WORKFLOW", curses.A_BOLD)
            self._safe_add(6, 2, "B starts the audited RAM loader; transfer bytes are confirmed chunk completions.")
            self._safe_add(8, 2, f"Transfer: {self.transfer_text}")
            self._safe_add(10, 2, "Boot wait is indeterminate; handoff is not Linux execution proof.")
            self._safe_add(12, 2, f"State: {self.operation}")
            if self.boot_started:
                self._safe_add(13, 2, f"Elapsed host time: {time.monotonic() - self.boot_started:.1f}s")
            for i, line in enumerate(self.messages[-max(0, bottom - 15):]):
                self._safe_add(14 + i, 2, line)
        elif self.view == 4:
            self._safe_add(4, 2, "USB SERIAL CONSOLE", curses.A_BOLD)
            self._safe_add(6, 2, "C attaches the existing libusb terminal bridge to Linux gadget 0525:a4a6.")
            self._safe_add(8, 2, "Bridge output is captured byte-for-byte in the session transcript and USB trace.")
            self._safe_add(10, 2, "One-shot greeting synchronization is left to the established bridge workflow.")
            self._safe_add(12, 2, "Press C only after a Linux serial gadget is enumerated.")
        elif self.view == 5:
            self._safe_add(4, 2, "DISPLAY", curses.A_BOLD)
            self._safe_add(6, 2, "LCD-003: physical PIO pattern frames were visually observed.")
            self._safe_add(8, 2, "Integrated candidate: 128x160 RGB565 /dev/fb0 read-write, no mmap.")
            self._safe_add(10, 2, "Physical framebuffer and screenshot capture remain unverified/unavailable.")
            self._safe_add(12, 2, "LavEmu captures are emulator output, not physical panel evidence.")
        elif self.view == 6:
            self._safe_add(4, 2, "DIAGNOSTICS", curses.A_BOLD)
            lines = (
                "USB-007 sequential payload probes: verified; concurrent and cable-reconnect cases pending.",
                "LCD-003 PIO patterns: physically visible; framebuffer pending.",
                "INPUT-001 individual keys: mapped; simultaneous 1+2 anomaly unresolved.",
                "MEM-002 no-PTY SLAB/SLOB snapshots: verified; PTY-enabled SLOB pending.",
                "RTC-001 seconds advance; raw month is zero and calendar read returns -EINVAL.",
                "LED-001 physical class control: pending. SD CMD0: timeout blocker.",
            )
            for i, line in enumerate(lines):
                self._safe_add(6 + i * 2, 2, line)
        elif self.view == 7:
            self._safe_add(4, 2, "RECENT LAVFLASH SESSIONS", curses.A_BOLD)
            for i, path in enumerate(self.history[:max(0, bottom - 6)]):
                self._safe_add(6 + i, 2, path.name)
            if not self.history:
                self._safe_add(6, 2, "No LavFlash-managed sessions yet.")
        elif self.view == 8:
            self._safe_add(4, 2, "SETTINGS", curses.A_BOLD)
            self._safe_add(6, 2, f"Build outputs: {self.out_root}")
            self._safe_add(8, 2, f"Session root: {session_root()}")
            self._safe_add(10, 2, "Poll interval: 1 second; USB IDs are read from sysfs.")
            self._safe_add(12, 2, "Persistent physical installation: unavailable in this milestone.")
            self._safe_add(14, 2, "Help: 1–9 views, ↑↓ select, B RAM boot, C console, Q quit.")
        elif self.view == 9:
            self._draw_hardware_acceptance()

    def _latest_acceptance_session(self) -> Path | None:
        root = ROOT / "build/out/hardware-acceptance/sessions"
        if not root.is_dir():
            return None
        paths = sorted(root.glob("*/session.json"),
                       key=lambda path: path.stat().st_mtime, reverse=True)
        return paths[0] if paths else None

    def _draw_hardware_acceptance(self) -> None:
        self._safe_add(4, 2, "HARDWARE ACCEPTANCE", curses.A_BOLD)
        path = self._latest_acceptance_session()
        if path is None:
            data = {}
            session_id = "none"
        else:
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                data = {}
            session_id = data.get("session_id", path.parent.name)
        results = data.get("results", {})
        try:
            manifest = json.loads((ROOT / "docs/acceptance/hardware_acceptance_bundle.json").read_text(encoding="utf-8"))
            profile_meta = next(item for item in manifest["profiles"]
                                if item["id"] == data.get("profile_id", "HW-A"))
        except (OSError, ValueError, KeyError, StopIteration):
            profile_meta = {}
        profile = data.get("profile_id", profile_meta.get("id", "HW-A"))
        artifact = data.get("artifact_sha256", profile_meta.get("sha256", "unknown"))
        requested = data.get("requested_targets") or profile_meta.get("applicable_tests", [])
        total = acceptance_result_total(requested) if requested else 15
        passed = sum(item.get("state") == "PASS" for item in results.values())
        failed = sum(item.get("state") in ("FAIL", "ABORTED") for item in results.values())
        pending = sum(item.get("state") in ("SKIPPED", "BLOCKED", "HARDWARE_PENDING",
                                              "USER_CONFIRMATION_REQUIRED")
                      for item in results.values())
        current = data.get("current_test") or ("none" if not data else "waiting for test")
        elapsed = "0s"
        created = data.get("created_utc")
        if created:
            try:
                start = datetime.fromisoformat(created.replace("Z", "+00:00"))
                seconds = max(0, int((datetime.now(timezone.utc) - start).total_seconds()))
                elapsed = f"{seconds // 60}m {seconds % 60}s"
            except (ValueError, TypeError):
                elapsed = "unavailable"
        interaction = next((item.get("result", "") for item in results.values()
                            if item.get("state") == "USER_CONFIRMATION_REQUIRED"), "none")
        report = data.get("report_dir", f"build/out/hardware-acceptance/reports/{session_id}")
        self._safe_add(6, 2, f"Profile: {profile}  State: {data.get('status', 'IDLE')}")
        self._safe_add(7, 2, f"Current test: {current}  Progress: {len(results)}/{total}")
        self._safe_add(8, 2, f"Passed: {passed}  Failed: {failed}  Pending: {pending}")
        self._safe_add(9, 2, f"Elapsed: {elapsed}  Session: {session_id}")
        self._safe_add(10, 2, f"Artifact: {artifact}", curses.A_DIM)
        self._safe_add(11, 2, f"User interaction: {interaction}")
        self._safe_add(12, 2, f"Report: {report}")
        self._safe_add(13, 2, "A run all  S select tests  R resume  V view report  X abort saved session",
                       curses.A_BOLD)

    def _run_acceptance(self, tests: str, resume: bool = False) -> None:
        script = ROOT / "tools/lavtest.py"
        session = self._latest_acceptance_session()
        if resume:
            if session is None:
                self.operation = "No saved acceptance session to resume"
                return
            command = [sys.executable, str(script), "resume", str(session), "--tests", tests]
        else:
            session_id = uuid.uuid4().hex[:10]
            session = ROOT / "build/out/hardware-acceptance/sessions" / session_id / "session.json"
            command = [sys.executable, str(script), "run", "--profile", "HW-A",
                       "--tests", tests, "--session-id", session_id,
                       "--session", str(session), "--boot"]
        curses.endwin()
        print("\n=== HARDWARE ACCEPTANCE ===")
        print(f"Profile: HW-A  Session: {session.parent.name}")
        print("Artifact and configuration hashes are checked before RAM boot.")
        print(f"Report: build/out/hardware-acceptance/reports/{session.parent.name}")
        started = time.monotonic()
        try:
            process = subprocess.Popen(command, cwd=ROOT)
            last_status = None
            while process.poll() is None:
                try:
                    data = json.loads(session.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    data = {}
                results = data.get("results", {})
                requested = data.get("requested_targets", [])
                if requested:
                    total = acceptance_result_total(requested)
                elif tests == "all":
                    total = 15
                else:
                    total = acceptance_result_total(tests.split(","))
                current = data.get("current_test") or "RAM boot / USB discovery"
                passed = sum(item.get("state") == "PASS" for item in results.values())
                failed = sum(item.get("state") in ("FAIL", "ABORTED") for item in results.values())
                pending = sum(item.get("state") in ("SKIPPED", "BLOCKED", "HARDWARE_PENDING",
                                                       "USER_CONFIRMATION_REQUIRED")
                              for item in results.values())
                elapsed = int(time.monotonic() - started)
                line = (f"{current}  {len(results)}/{total}  PASS {passed}  FAIL {failed}  "
                        f"PENDING {pending}  {elapsed // 60}m{elapsed % 60:02d}s  "
                        f"{data.get('artifact_sha256', 'hash pending')}")
                if line != last_status:
                    print("\r\033[2K" + line, end="", flush=True)
                    last_status = line
                time.sleep(0.5)
            print()
            if process.returncode:
                self.operation = f"HARDWARE ACCEPTANCE failed (exit {process.returncode})"
            else:
                self.operation = "HARDWARE ACCEPTANCE completed; inspect the saved report"
        except KeyboardInterrupt:
            if 'process' in locals() and process.poll() is None:
                process.send_signal(signal.SIGINT)
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.terminate()
                    process.wait(timeout=3)
            self.operation = "HARDWARE ACCEPTANCE aborted; session retained for resume"
        except OSError as exc:
            self.operation = f"HARDWARE ACCEPTANCE error: {exc}"
        finally:
            try:
                input("\nPress Enter to return to LavFlash...")
            except EOFError:
                pass
            self.screen.redrawwin()
            self.screen.refresh()
        self.history = self._history()

    def view_acceptance_report(self) -> None:
        session = self._latest_acceptance_session()
        if session is None:
            self.operation = "No saved acceptance session"
            return
        report = ROOT / "build/out/hardware-acceptance/reports" / session.parent.name / "report.md"
        if not report.is_file():
            self.operation = f"Report not written yet: {report}"
            return
        curses.endwin()
        print(report.read_text(encoding="utf-8"))
        try:
            input("\nPress Enter to return to LavFlash...")
        except EOFError:
            pass
        self.screen.redrawwin()
        self.screen.refresh()

    def _make_session(self, image) -> Path:
        root = session_root()
        root.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
        path = root / f"ram-{image.build_dir.name}-{stamp}"
        path.mkdir(mode=0o700)
        metadata = {
            "operation": "RAM boot",
            "build_dir": str(image.build_dir),
            "config_name": image.config_name,
            "image_size": image.image_size,
            "image_sha256": image.image_sha256,
            "package_size": image.package_size,
            "package_sha256": image.package_sha256,
            "stage_size": image.stage_size,
            "stage_sha256": image.stage_sha256,
            "features": list(image.features),
            "started_utc": datetime.now(timezone.utc).isoformat(),
            "started_monotonic": time.monotonic(),
        }
        (path / "session.json").write_text(json.dumps(metadata, indent=2) + "\n")
        return path

    def start_boot(self) -> None:
        if self.boot_thread and self.boot_thread.is_alive():
            self.operation = "RAM boot already running"
            return
        if not self.valid_images:
            self.operation = "No audited image available"
            return
        if self.selected is None:
            self.operation = "Select an image in the Images view before RAM boot"
            return
        image = self.valid_images[min(self.selected, len(self.valid_images) - 1)]
        self.session = self._make_session(image)
        self.boot_started = time.monotonic()
        self.brom_version = None
        self.hardware_id = None
        self.software_id = None
        self.transfer_text = "Waiting for RAM transfer..."
        self.transfer_started = None
        self.transfer_last = None
        self.view = 3
        self.operation = f"RAM boot: validating {image.build_dir.name}"
        self.messages = []
        self.boot_outcome = f"Running; logs: {self.session}"

        def worker() -> None:
            command = [sys.executable, str(ROOT / "tools/mt6261/lavos_boot.py"),
                       "--build-dir", str(image.build_dir), "--observe-seconds", "300",
                       "--wait-for-gadget", "boot"]
            rc = 1
            status = "failed before loader completed"
            try:
                proc = subprocess.Popen(command, cwd=ROOT, stdout=subprocess.PIPE,
                                        stderr=subprocess.STDOUT, text=True, bufsize=1)
                assert proc.stdout is not None
                with proc.stdout, (self.session / "boot.log").open("w") as log:
                    for line in proc.stdout:
                        log.write(line)
                        log.flush()
                        self.events.put(("line", line.rstrip("\n")))
                    rc = proc.wait()
                status = "completed" if rc == 0 else f"failed (exit {rc})"
            except Exception as exc:
                status = f"failed: {type(exc).__name__}: {exc}"
                try:
                    (self.session / "boot-error.txt").write_text(status + "\n")
                except OSError:
                    pass
            elapsed = time.monotonic() - (self.boot_started or time.monotonic())
            self.events.put(("done", (rc, elapsed, status)))
            metadata_path = self.session / "session.json"
            try:
                data = json.loads(metadata_path.read_text())
                data.update({"finished_utc": datetime.now(timezone.utc).isoformat(),
                             "return_code": rc, "elapsed_seconds": elapsed,
                             "outcome": status})
                metadata_path.write_text(json.dumps(data, indent=2) + "\n")
            except (OSError, json.JSONDecodeError) as exc:
                self.events.put(("line", f"LavFlash session metadata error: {exc}"))

        self.boot_thread = threading.Thread(target=worker, daemon=True)
        self.boot_thread.start()

    def handle_event(self) -> None:
        while True:
            try:
                kind, payload = self.events.get_nowait()
            except queue.Empty:
                break
            if kind == "line":
                line = str(payload)
                self.messages.append(line)
                if len(self.messages) > 80:
                    self.messages = self.messages[-80:]
                if line.startswith("session directory: ") and self.session:
                    metadata_path = self.session / "session.json"
                    try:
                        data = json.loads(metadata_path.read_text())
                        data["loader_session_directory"] = line.split(": ", 1)[1]
                        metadata_path.write_text(json.dumps(data, indent=2) + "\n")
                    except (OSError, json.JSONDecodeError) as exc:
                        self.messages.append(f"Could not update session metadata: {exc}")
                if "BROM version:" in line:
                    self.operation = "BootROM handshake response received"
                    match = re.search(r"BROM version:\s*(0x[0-9a-fA-F]+)", line)
                    if match:
                        self.brom_version = match.group(1)
                elif "HW =" in line:
                    self.operation = "BootROM hardware identification reported"
                    match = re.search(r"HW\s*=\s*([^,]+),\s*SW\s*=\s*(\S+)", line)
                    if match:
                        self.hardware_id, self.software_id = match.groups()
                elif "verified staging package" in line or "verified SYSRAM stage" in line:
                    self.operation = "RAM transfer/readback verification in progress"
                elif "jump_da response status=" in line:
                    self.operation = "Kernel handoff response received; execution unverified"
                elif "Linux gadget" in line and "detected" in line:
                    self.operation = "Linux gadget enumerated; serial interaction not yet verified"
                transfer_start = re.search(r"RAM transfer start bytes=(\d+)", line)
                transfer_progress = re.search(r"RAM transfer bytes=(\d+)/(\d+)", line)
                transfer_verified = re.search(r"RAM transfer verified bytes=(\d+)", line)
                if transfer_start:
                    total = int(transfer_start.group(1))
                    self.transfer_started = time.monotonic()
                    self.transfer_last = (0, self.transfer_started)
                    self.transfer_text = f"0 / {total:,} bytes"
                    self.operation = "RAM payload transfer started"
                elif transfer_progress:
                    sent, total = map(int, transfer_progress.groups())
                    now = time.monotonic()
                    rate_text = ""
                    if self.transfer_last:
                        delta = sent - self.transfer_last[0]
                        seconds = now - self.transfer_last[1]
                        if delta >= 0 and seconds > 0:
                            rate_text = f"; {delta / seconds:,.0f} B/s recent"
                    self.transfer_last = (sent, now)
                    duration = now - self.transfer_started if self.transfer_started else 0.0
                    self.transfer_text = f"{sent:,} / {total:,} bytes{rate_text}; {duration:.1f}s"
                    self.operation = "RAM payload transfer in progress"
                elif transfer_verified:
                    total = int(transfer_verified.group(1))
                    duration = time.monotonic() - self.transfer_started if self.transfer_started else 0.0
                    self.transfer_text = f"{total:,} / {total:,} bytes; checksum verified in {duration:.1f}s"
                    self.operation = "RAM payload checksum verified; readback follows"
            elif kind == "done":
                rc, elapsed, status = payload
                self.operation = f"Loader {status} in {elapsed:.1f}s; jump response is not Linux proof"
                self.boot_outcome = f"Loader {status}; {elapsed:.1f}s; inspect {self.session}"
                self.history = self._history()
                if rc == 0 and any(identity == "0525:a4a6" for identity, _ in usb_devices()):
                    self.operation = "Linux serial gadget detected; attaching existing bridge"
                    self.attach_console()

    def attach_console(self) -> None:
        devices = usb_devices()
        if not any(identity == "0525:a4a6" for identity, _ in devices):
            self.operation = "Console needs enumerated 0525:a4a6 gadget"
            return
        bridge = ROOT / "build/out/mt6261-usb-serial/host-tools/usb_serial_terminal"
        if not bridge.is_file():
            self.operation = f"Missing existing bridge: {bridge}"
            return
        if self.session is None:
            root = session_root()
            root.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
            self.session = root / f"console-{stamp}"
            self.session.mkdir(mode=0o700)
            (self.session / "session.json").write_text(json.dumps({
                "operation": "attach to already-running Linux USB serial gadget",
                "image_selected": False,
                "started_utc": datetime.now(timezone.utc).isoformat(),
            }, indent=2) + "\n")
        transcript = (self.session / "serial-transcript.bin").open("ab")
        trace = (self.session / "usb-trace.txt").open("ab")
        console_started = time.monotonic()
        console_record = {
            "started_utc": datetime.now(timezone.utc).isoformat(),
            "started_monotonic": console_started,
            "bridge": str(bridge),
            "first_userspace_greeting_utc": None,
            "first_userspace_greeting_monotonic": None,
            "ended_utc": None,
            "ended_monotonic": None,
            "elapsed_seconds": None,
            "exit_status": None,
            "end_reason": "active",
        }
        metadata_path = self.session / "session.json"
        try:
            metadata = json.loads(metadata_path.read_text())
            metadata.setdefault("console_sessions", []).append(console_record)
            metadata_path.write_text(json.dumps(metadata, indent=2) + "\n")
        except (OSError, json.JSONDecodeError) as exc:
            self.messages.append(f"Could not update console session metadata: {exc}")
        self.screen.clear()
        self.screen.refresh()
        curses.endwin()
        saved = termios.tcgetattr(sys.stdin.fileno())
        pid, master = pty.fork()
        if pid == 0:
            os.dup2(trace.fileno(), 2)
            if os.geteuid() == 0:
                os.execv(str(bridge), [str(bridge), "--trace"])
            os.execvp("sudo", ["sudo", str(bridge), "--trace"])
        child_status = None
        end_reason = "bridge exited or USB disconnected"
        greeting_scan = bytearray()
        greeting = b"LavOS Linux serial ready. Type help."
        try:
            tty.setraw(sys.stdin.fileno())
            self.operation = "Interactive USB serial session active"
            while True:
                ready, _, _ = select.select([master, sys.stdin.fileno()], [], [], 0.1)
                if master in ready:
                    try:
                        data = os.read(master, 4096)
                    except OSError:
                        break
                    if not data:
                        end_reason = "bridge output closed (disconnect or exit)"
                        break
                    os.write(sys.stdout.fileno(), data)
                    transcript.write(data); transcript.flush()
                    if console_record["first_userspace_greeting_monotonic"] is None:
                        greeting_scan.extend(data)
                        if greeting in greeting_scan:
                            greeted = time.monotonic()
                            console_record["first_userspace_greeting_utc"] = datetime.now(timezone.utc).isoformat()
                            console_record["first_userspace_greeting_monotonic"] = greeted
                            greeting_scan = bytearray()
                        elif len(greeting_scan) > len(greeting):
                            del greeting_scan[:-len(greeting)]
                if sys.stdin.fileno() in ready:
                    data = os.read(sys.stdin.fileno(), 1024)
                    if b"\x03" in data:
                        os.write(master, b"\x03")
                        end_reason = "user sent Ctrl-C to bridge"
                        break
                    if data:
                        os.write(master, data)
                waited, status = os.waitpid(pid, os.WNOHANG)
                if waited:
                    child_status = os.waitstatus_to_exitcode(status)
                    end_reason = "bridge process exited"
                    break
        finally:
            termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, saved)
            try:
                os.close(master)
            except OSError:
                pass
            try:
                waited, _ = os.waitpid(pid, os.WNOHANG)
                if not waited:
                    os.kill(pid, 15)
                    os.waitpid(pid, 0)
            except ChildProcessError:
                pass
            transcript.close(); trace.close()
            ended = time.monotonic()
            console_record.update({
                "ended_utc": datetime.now(timezone.utc).isoformat(),
                "ended_monotonic": ended,
                "elapsed_seconds": ended - console_started,
                "exit_status": child_status,
                "end_reason": end_reason,
            })
            try:
                metadata = json.loads(metadata_path.read_text())
                sessions = metadata.get("console_sessions", [])
                if sessions:
                    sessions[-1] = console_record
                metadata_path.write_text(json.dumps(metadata, indent=2) + "\n")
            except (OSError, json.JSONDecodeError) as exc:
                self.messages.append(f"Could not finalize console session metadata: {exc}")
            self.screen.redrawwin()
            self.screen.refresh()
            self.operation = "Serial bridge exited; transcript retained"

    def _run_external_step(self, title: str, command: list[str],
                           post_check=None) -> None:
        curses.endwin()
        print(f"\n=== {title} ===")
        print(" ".join(command))
        try:
            proc = subprocess.run(command, check=False)
            if proc.returncode != 0:
                self.operation = f"{title} failed (exit {proc.returncode})"
            elif post_check is not None:
                self.operation = post_check()
            else:
                self.operation = f"{title} completed"
        except OSError as exc:
            self.operation = f"{title} error: {exc}"
        finally:
            try:
                input("\nPress Enter to return to LavFlash...")
            except EOFError:
                pass
            self.screen.redrawwin()
            self.screen.refresh()

    def backup_nor(self) -> None:
        if not MTK_DUMP.is_file() or not MTK_PAYLOAD.is_file():
            self.operation = "mtk_dump or payload.bin missing under references/re-mt6261"
            return
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        dest = backup_root() / stamp
        dest.mkdir(parents=True, exist_ok=True)
        pass1 = dest / "nor-backup-pass1.bin"
        pass2 = dest / "nor-backup-pass2.bin"
        cmd = [
            "sudo", str(MTK_DUMP),
            "connect",
            "simple_da", str(MTK_PAYLOAD), "0x70008000",
            "flash_id",
            "read_flash", "0", hex(NOR_CAPACITY), str(pass1),
            "read_flash", "0", hex(NOR_CAPACITY), str(pass2),
        ]

        def verify() -> str:
            h1 = sha256(pass1.read_bytes())
            h2 = sha256(pass2.read_bytes())
            if h1 != h2:
                return f"BACKUP MISMATCH! pass1={h1[:12]} pass2={h2[:12]}"
            print(f"VERIFIED BACKUP OK: {pass1} ({h1})")
            return f"Backup verified: {h1[:16]}... ({dest.name})"

        self._run_external_step("READ-ONLY 4 MiB NOR BACKUP (2 PASSES)", cmd, verify)

    def flash_persistent_nor(self) -> None:
        if not MTK_DUMP.is_file() or not MTK_PAYLOAD.is_file():
            self.operation = "mtk_dump or payload.bin missing under references/re-mt6261"
            return
        if self._explicit_persistent_gfh is None:
            try:
                self.persistent_gfh = resolve_default_persistent_gfh(self.out_root)
            except (OSError, ValueError) as exc:
                self.operation = f"Persistent manifest rejected: {exc}"
                return
        try:
            if self._explicit_persistent_gfh is None and not os.environ.get("LAVOS_PERSISTENT_GFH", "").strip():
                _, meta = resolve_manifest_artifact()
            else:
                meta = inspect_persistent_gfh(self.persistent_gfh)
        except (OSError, ValueError) as exc:
            self.operation = f"Persistent GFH rejected: {exc}"
            return
        curses.endwin()
        print("\n=== PERSISTENT NOR FLASH (0x00A000..0x1FC000) ===")
        print(f"Artifact:   {meta['path']}")
        if "manifest_key" in meta:
            print(f"Manifest:   {meta['manifest_key']} ({meta['classification']}, rev {meta['source_revision']})")
            print(f"Profile:    {meta['profile']}")
        print(f"Size:       {meta['size']:,} B (erase 0x{meta['erase_len']:x} B, headroom {meta['headroom']:,} B)")
        print(f"SHA-256:    {meta['sha256']}")
        print(f"Entry:      0x{meta['entry_addr']:08x}")
        print("Protected:  0x000000..0x00A000 (BL1/EXT_BL) and 0x1FC000..0x400000 (pool/NVRAM) UNTOUCHED.")
        if sys.stdin.isatty():
            try:
                termios.tcflush(sys.stdin.fileno(), termios.TCIFLUSH)
            except termios.error:
                pass
        try:
            answer = input("Type FLASH to erase, write, and readback-verify (anything else cancels): ").strip()
        except EOFError:
            answer = ""
        if answer.upper() != "FLASH":
            self.operation = f"Persistent NOR flash cancelled (got {answer!r})"
            self.screen.redrawwin()
            self.screen.refresh()
            return
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        readback = backup_root() / f"verify-readback-{stamp}.bin"
        readback.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            "sudo", str(MTK_DUMP),
            "connect",
            "simple_da", str(MTK_PAYLOAD), "0x70008000",
            "flash_id",
            "erase_flash", hex(NOR_SLOT_START), hex(meta["erase_len"]),
            "write_flash", hex(NOR_SLOT_START), "0", "0", str(self.persistent_gfh),
            "read_flash", hex(NOR_SLOT_START), str(meta["size"]), str(readback),
        ]
        try:
            proc = subprocess.run(cmd, check=False)
            if proc.returncode != 0:
                self.operation = f"NOR flash failed (exit {proc.returncode})"
            else:
                got = sha256(readback.read_bytes())
                if got == meta["sha256"]:
                    print(f"\nREADBACK VERIFY PASSED: {got}")
                    self.operation = f"NOR flashed & verified: {got[:16]}..."
                else:
                    print(f"\nREADBACK MISMATCH! expected={meta['sha256']} got={got}")
                    self.operation = f"NOR READBACK MISMATCH! got={got[:16]}..."
        except OSError as exc:
            self.operation = f"NOR flash error: {exc}"
        finally:
            try:
                input("\nPress Enter to return to LavFlash...")
            except EOFError:
                pass
            self.screen.redrawwin()
            self.screen.refresh()

    def run(self) -> None:
        while True:
            self.handle_event()
            if time.monotonic() >= self.refresh_at:
                self.state = state_for_devices(usb_devices())
                self.refresh_at = time.monotonic() + 1
            self._draw()
            key = self.screen.getch()
            if key in (ord("q"), ord("Q")):
                if self.boot_thread and self.boot_thread.is_alive():
                    self.operation = "Boot is active; wait for completion before quitting"
                    continue
                return
            if ord("1") <= key <= ord("9"):
                self.view = key - ord("1")
            elif key == ord("0"):
                self.view = 9
            elif key in (curses.KEY_DOWN, ord("j")) and self.valid_images:
                base = -1 if self.selected is None else self.selected
                self.selected = min(base + 1, len(self.valid_images) - 1)
            elif key in (curses.KEY_UP, ord("k")) and self.valid_images:
                self.selected = max(0, self.selected - 1) if self.selected is not None else len(self.valid_images) - 1
            elif key in (ord("b"), ord("B")):
                self.start_boot()
            elif key in (ord("c"), ord("C")):
                self.attach_console()
            elif self.view == 9 and key in (ord("r"), ord("R")):
                self._run_acceptance("all", resume=True)
            elif key in (ord("r"), ord("R")):
                self.backup_nor()
            elif key in (ord("f"), ord("F")):
                self.flash_persistent_nor()
            elif key in (ord("?"), ord("h")):
                self.view = 8
                self.operation = "Keys: 1–9 view, ↑↓ image, B RAM boot, C console, F flash NOR, R backup, Q quit"
            elif self.view == 9 and key in (ord("a"), ord("A")):
                self._run_acceptance("all")
            elif self.view == 9 and key in (ord("s"), ord("S")):
                curses.endwin()
                try:
                    selected = input("Tests (comma-separated or all): ").strip() or "all"
                except EOFError:
                    selected = "all"
                self.screen.redrawwin()
                self.screen.refresh()
                self._run_acceptance(selected)
            elif self.view == 9 and key in (ord("v"), ord("V")):
                self.view_acceptance_report()
            elif self.view == 9 and key in (ord("x"), ord("X")):
                session = self._latest_acceptance_session()
                if session is None:
                    self.operation = "No saved acceptance session to abort"
                else:
                    command = [sys.executable, str(ROOT / "tools/lavtest.py"), "abort", str(session)]
                    self._run_external_step("ABORT SAVED HARDWARE ACCEPTANCE", command)


def run_tui(out_root: Path, persistent_gfh: Path | None = None) -> None:
    curses.wrapper(lambda screen: LavFlash(screen, out_root, persistent_gfh=persistent_gfh).run())

