#!/usr/bin/env python3
"""RAM-only MT6261 stage diagnostics and Linux handoff controller."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
import re
import struct
import subprocess
import sys
import time
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MTK_DUMP = ROOT / "build/out/mt6261/host-tools/mtk_dump_hold/mtk_dump_hold"
OUT = ROOT / "build/out/mt6261"
IMAGE = OUT / "arch/arm/boot/Image"
PACKAGE = OUT / "handoff/staged-image.bin"
STAGE_DIR = OUT / "handoff/diagnostic"
MANIFEST = STAGE_DIR / "manifest.json"
IMAGE_BASE = 0x00008000
STAGING = 0x00200000
STAGE_BASE = 0x70008800
STAGE_STATUS = 0x7000A800
TRACE = 0x00003000
TRACE_SIZE = 28
PACKAGE_MAGIC = 0x4C415649
IMAGE_EXPECTED = (841184, "6a4014f8c76d5f6d4d35ec5e2f49632266a3179cdc902a976262f7d9b0a49094")
PACKAGE_EXPECTED = (841200, "551aabd0fbb7dd429ecf4c4657968478d322b91e40aa7d9626999309e4786bac")
BOUNDARIES = {
    1: "initial ARM assembly entry (before mode/stack setup)",
    2: "SVC mode and SYSRAM stack initialized",
    3: "C loader entry",
    4: "cache-off and PSRAM remap checks passed",
    5: "package header and bounds validated",
    6: "source CRC validated",
    7: "kernel copy completed",
    8: "destination CRC validated",
    9: "final Linux handoff prepared (stage parks before branch)",
}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_manifest_stage(checkpoint: int) -> bytes:
    if not MANIFEST.is_file():
        raise RuntimeError("diagnostic stages are missing; run `make mt6261-stage-diagnostics`")
    manifest = json.loads(MANIFEST.read_text())
    item = manifest.get(str(checkpoint))
    if not item:
        raise RuntimeError(f"stage checkpoint {checkpoint} absent from {MANIFEST}")
    path = STAGE_DIR / item["file"]
    data = path.read_bytes()
    if len(data) != item["size"] or sha(data) != item["sha256"]:
        raise RuntimeError(f"SYSRAM stage integrity mismatch: {path}")
    if len(data) > STAGE_STATUS - STAGE_BASE:
        raise RuntimeError("SYSRAM stage overlaps its status word")
    return data


def validate_artifacts(checkpoint: int | None = None) -> tuple[bytes, bytes, bytes]:
    def read_pinned(path: Path, expected: tuple[int, str]) -> bytes:
        data = path.read_bytes()
        if len(data) != expected[0] or sha(data) != expected[1]:
            raise RuntimeError(f"artifact mismatch: {path.relative_to(ROOT)}")
        return data

    if OUT != ROOT / "build/out/mt6261":
        report = OUT / "handoff/sizes.txt"
        if not report.is_file():
            raise RuntimeError(f"missing audited artifact manifest: {report}")
        records = {}
        for line in report.read_text().splitlines():
            fields = line.split()
            if len(fields) == 5 and fields[2] == "bytes," and fields[3] == "SHA-256":
                records[fields[0].rstrip(":")] = (int(fields[1]), fields[4])
        image_hash = records.get("Image", (None, None))[1]
        package_hash = records.get("staged-image.bin", (None, None))[1]
        if not image_hash or not package_hash:
            raise RuntimeError(f"invalid audited artifact manifest: {report}")
        image = IMAGE.read_bytes()
        package = PACKAGE.read_bytes()
        if ((len(image), sha(image)) != records["Image"] or
                (len(package), sha(package)) != records["staged-image.bin"]):
            raise RuntimeError("alternate build artifacts differ from the audit manifest")
    else:
        image = read_pinned(IMAGE, IMAGE_EXPECTED)
        package = read_pinned(PACKAGE, PACKAGE_EXPECTED)
    magic, image_size, resident_end, crc = struct.unpack_from("<4I", package)
    if (magic != PACKAGE_MAGIC or image_size != len(image) or package[16:] != image or
            crc != zlib.crc32(image) or not IMAGE_BASE < resident_end <= STAGING):
        raise RuntimeError("staging package header, Image or CRC validation failed")
    if checkpoint is None:
        stage = load_manifest_stage(0)
    else:
        stage = load_manifest_stage(checkpoint)
    return image, package, stage


def device_present(vendor: str = "0e8d", product: str = "0003") -> bool:
    root = Path("/sys/bus/usb/devices")
    if not root.is_dir():
        return False
    for device in root.iterdir():
        try:
            if ((device / "idVendor").read_text().strip().lower() == vendor and
                    (device / "idProduct").read_text().strip().lower() == product):
                return True
        except OSError:
            continue
    return False


def lavos_gadget_id() -> str | None:
    for product in ("a4a0", "a4a6"):
        if device_present("0525", product):
            return f"0525:{product}"
    return None


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def usb_inventory() -> str:
    lines = [f"captured_utc={utc_now()}", f"captured_monotonic={time.monotonic():.6f}"]
    root = Path("/sys/bus/usb/devices")
    if not root.is_dir():
        return "\n".join(lines + ["sysfs_unavailable"]) + "\n"
    for device in sorted(root.iterdir()):
        try:
            values = {}
            for key in ("idVendor", "idProduct", "bcdDevice", "manufacturer",
                        "product", "serial", "devnum", "busnum", "speed", "authorized"):
                path = device / key
                if path.is_file():
                    values[key] = path.read_text(errors="replace").strip()
            if "idVendor" in values:
                lines.append(f"{device.name}: " + " ".join(
                    f"{key}={value!r}" for key, value in values.items()))
        except OSError as exc:
            lines.append(f"{device.name}: read_error={exc}")
    return "\n".join(lines) + "\n"


class USBMonitor:
    def __init__(self, directory: Path):
        self.directory = directory
        self.process = None
        self.log = None

    def start(self) -> None:
        (self.directory / "usb-before.txt").write_text(usb_inventory())
        monitor = shutil_which("udevadm")
        if not monitor:
            (self.directory / "usb-monitor-error.txt").write_text("udevadm not found\n")
            return
        self.log = (self.directory / "usb-udev.log").open("w")
        try:
            self.process = subprocess.Popen(
                [monitor, "monitor", "--kernel", "--property", "--subsystem-match=usb"],
                stdout=self.log, stderr=subprocess.PIPE, text=True,
            )
            (self.directory / "usb-monitor-start.txt").write_text(
                f"command=udevadm monitor --kernel --property --subsystem-match=usb\n"
                f"started_utc={utc_now()}\nstarted_monotonic={time.monotonic():.6f}\n"
            )
        except OSError as exc:
            (self.directory / "usb-monitor-error.txt").write_text(f"{exc}\n")
            self.log.close()
            self.log = None

    def stop(self) -> None:
        if self.process is not None:
            if self.process.poll() is None:
                self.process.terminate()
            try:
                _, stderr = self.process.communicate(timeout=2)
            except subprocess.TimeoutExpired:
                self.process.kill()
                _, stderr = self.process.communicate()
            if stderr:
                (self.directory / "usb-monitor-stderr.txt").write_text(stderr)
            (self.directory / "usb-monitor-exit.txt").write_text(
                f"returncode={self.process.returncode}\n"
            )
        if self.log is not None:
            self.log.close()
        (self.directory / "usb-after.txt").write_text(usb_inventory())
        try:
            result = subprocess.run(["dmesg", "--color=never"], capture_output=True,
                                    text=True, timeout=5, check=False)
            if result.returncode == 0:
                (self.directory / "host-dmesg.txt").write_text(result.stdout)
            else:
                reason = result.stderr.strip() or f"dmesg exited {result.returncode}"
                (self.directory / "host-dmesg-unavailable.txt").write_text(reason + "\n")
        except (OSError, subprocess.TimeoutExpired) as exc:
            (self.directory / "host-dmesg-unavailable.txt").write_text(f"{exc}\n")


def shutil_which(command: str) -> str | None:
    paths = os.environ.get("PATH", "").split(os.pathsep)
    for path in paths:
        candidate = Path(path) / command
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return None


class Session:
    def __init__(self, directory: Path):
        self.directory = directory
        self.log = (directory / "host.log").open("w")
        self.sequence = 0
        self.timeline = (directory / "boot-events.jsonl").open("a")

    def event(self, name: str, **fields: object) -> None:
        record = {
            "event": name,
            "utc": utc_now(),
            "monotonic_seconds": time.monotonic(),
            **fields,
        }
        self.timeline.write(json.dumps(record, sort_keys=True) + "\n")
        self.timeline.flush()

    def close(self) -> None:
        self.log.close()
        self.timeline.close()

    def run(self, *args: str) -> None:
        if not MTK_DUMP.is_file():
            raise RuntimeError("patched mtk_dump missing; run `tools/mt6261/build_mtk_dump_hold.sh`")
        self.sequence += 1
        command = [str(MTK_DUMP), "--wait", "5", "--verbose", "1", *args]
        stdout_path = self.directory / f"command-{self.sequence:02d}.stdout"
        stderr_path = self.directory / f"command-{self.sequence:02d}.stderr"
        line = "$ " + " ".join(command) + "\n"
        self.log.write(line)
        self.log.flush()
        started = time.monotonic()
        self.event("brom_transaction_started", sequence=self.sequence,
                   command=[Path(command[0]).name, *args])
        result = subprocess.Popen(command, cwd=ROOT, text=True, bufsize=1,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        transfer_started = started
        assert result.stdout is not None
        with result.stdout, stdout_path.open("w") as output:
            for line in result.stdout:
                output.write(line)
                output.flush()
                print(line, end="", flush=True)
                self.log.write(line)
                self.log.flush()
                transfer_start = re.search(r"RAM transfer start bytes=(\d+)", line)
                if transfer_start:
                    transfer_started = time.monotonic()
                    self.event("ram_transfer_started", total_bytes=int(transfer_start.group(1)))
                match = re.search(r"RAM transfer bytes=(\d+)/(\d+)", line)
                if match:
                    transferred, total = map(int, match.groups())
                    now = time.monotonic()
                    duration = max(now - transfer_started, 1e-6)
                    self.event("ram_transfer_progress", transferred_bytes=transferred,
                               total_bytes=total, elapsed_seconds=duration,
                               average_completed_payload_throughput_bps=transferred / duration)
                verified = re.search(r"RAM transfer verified bytes=(\d+)", line)
                if verified:
                    self.event("ram_transfer_verified", total_bytes=int(verified.group(1)),
                               elapsed_seconds=time.monotonic() - transfer_started)
        return_code = result.wait()
        stderr_path.write_text("merged with stdout by the monitored helper\n")
        self.event("brom_transaction_finished", sequence=self.sequence,
                   return_code=return_code, elapsed_seconds=time.monotonic() - started,
                   transaction_scope="bundled libusb command; internal phase timings unavailable")
        if return_code:
            raise RuntimeError(f"mtk_dump exited {return_code}; see {stdout_path.name}")


def word_file(session: Path, name: str, value: int, width: int) -> Path:
    path = session / name
    path.write_bytes(value.to_bytes(width, "little"))
    return path


def setup_args(directory: Path) -> list[str]:
    cache = word_file(directory, "cache-control.bin", 0x010C, 2)
    invalidate = word_file(directory, "cache-invalidate.bin", 3, 4)
    remap = word_file(directory, "emi-remap.bin", 3, 2)
    return [
        "write16", "0xA0530000", "0", "2", str(cache),
        "write32", "0xA0530004", "0", "4", str(invalidate),
        "write16", "0xA0510000", "0", "2", str(remap),
    ]


def check_readback(directory: Path, name: str, expected: bytes, label: str) -> None:
    path = directory / name
    actual = path.read_bytes()
    if actual != expected:
        raise RuntimeError(f"{label} readback mismatch; raw bytes retained at {path}")
    print(f"verified {label}: {len(actual)} bytes")


def run_session(checkpoint: int | None, observe_seconds: float, wait_for_gadget: bool) -> int:
    stamp = time.strftime("%Y%m%d-%H%M%S")
    label = "linux-ram" if checkpoint is None else f"stage-boundary-{checkpoint}"
    directory = OUT / "hardware" / f"{label}-{stamp}"
    directory.mkdir(parents=True, exist_ok=False)
    print(f"session directory: {directory}")
    session_timeline = (directory / "boot-events.jsonl").open("w")

    def event(name: str, **fields: object) -> None:
        record = {"event": name, "utc": utc_now(),
                  "monotonic_seconds": time.monotonic(), **fields}
        session_timeline.write(json.dumps(record, sort_keys=True) + "\n")
        session_timeline.flush()

    usb_monitor = USBMonitor(directory)
    try:
        event("session_created", build_dir=str(OUT), checkpoint=checkpoint)
        validation_start = time.monotonic()
        image, package, stage = validate_artifacts(checkpoint)
        event("artifact_validation_finished", elapsed_seconds=time.monotonic() - validation_start,
              image_bytes=len(image), package_bytes=len(package), stage_bytes=len(stage),
              image_sha256=sha(image), package_sha256=sha(package), stage_sha256=sha(stage))
        event("initial_bootrom_enumeration_check", detected=device_present())
        if not device_present():
            raise RuntimeError("BootROM 0e8d:0003 not detected; enter BootROM before running")
        if not MTK_DUMP.is_file():
            raise RuntimeError("patched host helper missing; build it before device entry")
        usb_monitor.start()
        event("host_usb_monitor_started", usb_monitor=usb_monitor.process is not None)
        (directory / "staged-image.bin").write_bytes(package)
        (directory / "selected-stage.bin").write_bytes(stage)
        print(f"Artifact validation passed: Image={len(image)}, package={len(package)}, stage={len(stage)} bytes")
        if checkpoint is not None:
            print(f"selected boundary {checkpoint}: {BOUNDARIES[checkpoint]}")

        session = Session(directory)
        try:
            # Stage upload (and package for loader checkpoints) is one BROM session.
            cache_path = directory / "initial-cache-read.bin"
            remap_path = directory / "initial-remap-read.bin"
            stage_path = directory / "stage-readback.bin"
            commands = ["connect", *setup_args(directory)]
            if checkpoint is None or checkpoint >= 5:
                package_path = directory / "package-readback.bin"
                commands += ["send_da", str(directory / "staged-image.bin"), hex(STAGING), "0"]
            commands += ["send_da", str(directory / "selected-stage.bin"), hex(STAGE_BASE), "0"]
            commands += [
                "read16", "0xA0530000", "2", str(cache_path),
                "read16", "0xA0510000", "2", str(remap_path),
            ]
            if checkpoint is None or checkpoint >= 5:
                commands += ["read32", hex(STAGING), str(len(package)), str(package_path)]
            commands += ["read32", hex(STAGE_BASE), str(len(stage)), str(stage_path)]
            session.run(*commands)
            check_readback(directory, cache_path.name, (0x010C).to_bytes(2, "little"), "initial cache control")
            check_readback(directory, remap_path.name, (3).to_bytes(2, "little"), "initial EMI remap")
            if checkpoint is None or checkpoint >= 5:
                check_readback(directory, package_path.name, package, "staging package")
            check_readback(directory, stage_path.name, stage, "SYSRAM stage")
            print("RAM staging verified")

            status_path = directory / "preexisting-stage-status-read.bin"
            cache_final = directory / "final-cache-read.bin"
            remap_final = directory / "final-remap-read.bin"
            # Keep final config, readback and jump on the same BROM handle.
            # BROM status word 3 rejected a write32 clear to SYSRAM on the
            # first diagnostic run; the stage itself publishes fresh status.
            jump_started_utc = utc_now()
            jump_started_mono = time.monotonic()
            event("kernel_handoff_transaction_started")
            (directory / "boot-timeline.txt").write_text(
                f"jump_command_started_utc={jump_started_utc}\n"
                f"jump_command_started_monotonic={jump_started_mono:.6f}\n"
            )
            session.run(
                "connect",
                "read32", hex(STAGE_STATUS), "4", str(status_path),
                *setup_args(directory),
                "read16", "0xA0530000", "2", str(cache_final),
                "read16", "0xA0510000", "2", str(remap_final),
                "jump_da", hex(STAGE_BASE),
            )
            jump_returned_utc = utc_now()
            jump_returned_mono = time.monotonic()
            event("kernel_handoff_transaction_returned",
                  elapsed_seconds=jump_returned_mono - jump_started_mono,
                  result="protocol response; Linux execution unverified")
            with (directory / "boot-timeline.txt").open("a") as timeline:
                timeline.write(f"jump_command_returned_utc={jump_returned_utc}\n")
                timeline.write(f"jump_command_returned_monotonic={jump_returned_mono:.6f}\n")
                timeline.write("jump_response=protocol returned; execution state unknown\n")
            status_before = int.from_bytes(status_path.read_bytes(), "little")
            print(
                f"pre-existing SYSRAM status: 0x{status_before:08x} "
                "(stale until selected stage writes a checkpoint)"
            )
            check_readback(directory, cache_final.name, (0x010C).to_bytes(2, "little"), "final cache control")
            check_readback(directory, remap_final.name, (3).to_bytes(2, "little"), "final EMI remap")
            print("Handoff configuration verified; jump command returned a protocol response.")
            print("Execution state unknown until the selected independent indication is observed.")
            if checkpoint is not None:
                print("Expected indication: keypad LED turns on and remains on at the selected boundary.")
                print("If it stays off, report that; do not infer reset from USB state.")
            else:
                print("Linux execution is not verified by the jump response; no automatic reconnect was attempted.")
        except Exception:
            (directory / "execution-state.txt").write_text("unknown; see host.log and command artifacts\n")
            raise
        finally:
            session.close()
        if wait_for_gadget and checkpoint is None:
            print(f"waiting up to {observe_seconds:g} seconds for LavOS gadget 0525:a4a0 or 0525:a4a6")
            deadline = time.monotonic() + observe_seconds
            found_id = None
            while time.monotonic() < deadline:
                found_id = lavos_gadget_id()
                if found_id:
                    event("linux_gadget_enumerated", device=found_id,
                          elapsed_since_handoff_seconds=time.monotonic() - jump_returned_mono,
                          execution="enumeration only")
                    break
                time.sleep(0.25)
            (directory / "gadget-detection.txt").write_text(
                f"detected={str(bool(found_id)).lower()}\n"
                f"device={found_id or 'none'}\n"
                f"captured_utc={utc_now()}\n"
                f"captured_monotonic={time.monotonic():.6f}\n"
            )
            print(f"Linux gadget {found_id} detected; stopping event wait early." if found_id else
                  "Linux gadget not detected before timeout.")
            if not found_id:
                event("linux_gadget_wait_timeout", timeout_seconds=observe_seconds)
        else:
            print(f"collecting host USB events for {observe_seconds:g} seconds")
            time.sleep(observe_seconds)
        usb_monitor.stop()
        event("host_usb_observation_finished", wait_for_gadget=wait_for_gadget,
              observation_seconds=observe_seconds)
        with (directory / "boot-timeline.txt").open("a") as timeline:
            timeline.write(f"observation_finished_utc={utc_now()}\n")
            timeline.write(f"observation_finished_monotonic={time.monotonic():.6f}\n")
        (directory / "execution-state.txt").write_text("unknown after jump; requires independent checkpoint evidence\n")
        print(f"raw logs and readbacks retained: {directory}")
        session_timeline.close()
        return 0
    except (OSError, ValueError, subprocess.CalledProcessError, RuntimeError, KeyError) as exc:
        usb_monitor.stop()
        event("session_failed", error=str(exc))
        session_timeline.close()
        (directory / "execution-state.txt").write_text(f"unknown; {exc}\n")
        print(f"lavos_boot: {exc}", file=sys.stderr)
        print(f"partial artifacts retained: {directory}", file=sys.stderr)
        return 1


def main() -> int:
    global OUT, IMAGE, PACKAGE, STAGE_DIR, MANIFEST
    parser = argparse.ArgumentParser(description="RAM-only MT6261 diagnostics; no flash commands")
    parser.add_argument("--build-dir", type=Path, default=ROOT / "build/out/mt6261",
                        help="audited MT6261 build output (default: build/out/mt6261)")
    parser.add_argument("--observe-seconds", type=float, default=300,
                        help="collect unprivileged USB events for this long after jump (default: 300)")
    parser.add_argument("--wait-for-gadget", action="store_true",
                        help="stop waiting early when Linux Gadget Zero or generic serial appears")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status", help="inspect USB enumeration only")
    sub.add_parser("boot", help="stage and attempt the current Linux Image in RAM")
    diag = sub.add_parser("diagnose", help="run one isolated SYSRAM execution-boundary test")
    diag.add_argument("checkpoint", type=int, choices=range(1, 10))
    args = parser.parse_args()
    OUT = args.build_dir.resolve()
    IMAGE = OUT / "arch/arm/boot/Image"
    PACKAGE = OUT / "handoff/staged-image.bin"
    STAGE_DIR = OUT / "handoff/diagnostic"
    MANIFEST = STAGE_DIR / "manifest.json"
    if not 1 <= args.observe_seconds <= 900:
        parser.error("--observe-seconds must be between 1 and 900")
    if args.command == "status":
        present = device_present()
        print("0e8d:0003 detected" if present else "0e8d:0003 not detected")
        print("USB enumeration is not execution evidence")
        return 0 if present else 1
    return run_session(None if args.command == "boot" else args.checkpoint,
                       args.observe_seconds, args.wait_for_gadget)


if __name__ == "__main__":
    raise SystemExit(main())
