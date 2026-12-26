#!/usr/bin/env python3
"""Run bounded txprobe and meminfo checks through the existing USB bridge."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import pty
import selectors
import signal
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
PROMPT = b"lavos> "


def drain_until_prompt(proc: subprocess.Popen, selector: selectors.BaseSelector,
                       stdout: bytearray, stderr: bytearray,
                       target: int, timeout: float) -> None:
    deadline = time.monotonic() + timeout
    prompt_count = stdout.count(PROMPT)
    while prompt_count < target:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError(f"timed out waiting for prompt {target}")
        for key, _ in selector.select(remaining):
            chunk = os.read(key.fd, 65536)
            if not chunk:
                selector.unregister(key.fileobj)
                continue
            if key.data == "stdout":
                stdout.extend(chunk)
                prompt_count = stdout.count(PROMPT)
            else:
                stderr.extend(chunk)
        if proc.poll() is not None and prompt_count < target:
            raise RuntimeError(f"terminal bridge exited with status {proc.returncode}")


def drain_until_help_prompt(proc: subprocess.Popen,
                            selector: selectors.BaseSelector,
                            stdout: bytearray, stderr: bytearray,
                            timeout: float) -> None:
    """Synchronize a host reconnect when the userspace greeting was one-shot."""
    deadline = time.monotonic() + timeout
    while True:
        help_at = stdout.find(b"Commands:")
        if help_at >= 0 and stdout.find(PROMPT, help_at) >= 0:
            return
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("timed out waiting for help response after reconnect sync")
        for key, _ in selector.select(remaining):
            chunk = os.read(key.fd, 65536)
            if not chunk:
                selector.unregister(key.fileobj)
                continue
            if key.data == "stdout":
                stdout.extend(chunk)
            else:
                stderr.extend(chunk)
        if proc.poll() is not None:
            raise RuntimeError(f"terminal bridge exited with status {proc.returncode}")


def collect_after_stop(proc: subprocess.Popen,
                       selector: selectors.BaseSelector,
                       stdout: bytearray, stderr: bytearray,
                       timeout: float = 3.0) -> None:
    deadline = time.monotonic() + timeout
    while selector.get_map() and time.monotonic() < deadline:
        for key, _ in selector.select(max(0.0, deadline - time.monotonic())):
            chunk = os.read(key.fd, 65536)
            if not chunk:
                selector.unregister(key.fileobj)
            elif key.data == "stdout":
                stdout.extend(chunk)
            else:
                stderr.extend(chunk)
    if proc.poll() is None:
        proc.kill()
        proc.wait(timeout=2)


def run(bridge: Path, output_dir: Path, count: int, timeout: float) -> int:
    if not bridge.is_file():
        raise FileNotFoundError(f"terminal bridge not found: {bridge}")
    if not 1 <= count <= 100:
        raise ValueError("count must be between 1 and 100")
    output_dir.mkdir(parents=True, exist_ok=True)
    master, slave = pty.openpty()
    proc = subprocess.Popen([str(bridge), "--trace"], stdin=slave,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            close_fds=True)
    os.close(slave)
    assert proc.stdout is not None and proc.stderr is not None
    selector = selectors.DefaultSelector()
    selector.register(proc.stdout, selectors.EVENT_READ, "stdout")
    selector.register(proc.stderr, selectors.EVENT_READ, "stderr")
    stdout = bytearray()
    stderr = bytearray()
    started = time.monotonic()
    failure = None
    startup_sync = "boot greeting"

    try:
        try:
            drain_until_prompt(proc, selector, stdout, stderr, 1,
                               min(timeout, 2.0))
        except TimeoutError:
            # /init writes its greeting once, when it opens ttyGS0. After a
            # host bridge reconnects, the process can be waiting in read()
            # without repeating that greeting. A harmless help command proves
            # the existing userspace TTY path is responsive before the probe.
            startup_sync = "help command (host reconnect)"
            os.write(master, b"help\r")
            drain_until_help_prompt(proc, selector, stdout, stderr, timeout)
        for index in range(count):
            target = stdout.count(PROMPT) + 1
            os.write(master, b"txprobe\r")
            drain_until_prompt(proc, selector, stdout, stderr, target, timeout)
            print(f"txprobe {index + 1}/{count}: prompt returned")

        target = stdout.count(PROMPT) + 1
        os.write(master, b"meminfo\r")
        drain_until_prompt(proc, selector, stdout, stderr, target, timeout)
    except (OSError, RuntimeError, TimeoutError) as exc:
        failure = str(exc)
    finally:
        if proc.poll() is None:
            proc.send_signal(signal.SIGINT)
        collect_after_stop(proc, selector, stdout, stderr)
        if proc.stdout is not None:
            proc.stdout.close()
        if proc.stderr is not None:
            proc.stderr.close()
        os.close(master)
        selector.close()

    transcript = output_dir / "terminal-output.bin"
    trace = output_dir / "transfer-trace.txt"
    transcript.write_bytes(stdout)
    trace.write_bytes(stderr)
    (output_dir / "terminal-output.txt").write_text(
        stdout.decode("utf-8", errors="replace"), encoding="utf-8")

    audit_path = ROOT / "tools/mt6261/usb_trace_audit.py"
    audit = subprocess.run([sys.executable, str(audit_path), str(trace),
                            "--expect-count", str(count), "--json"],
                           text=True, capture_output=True, check=False)
    audit_file = output_dir / "integrity-audit.json"
    audit_file.write_text(audit.stdout or audit.stderr, encoding="utf-8")
    meminfo_count = stdout.count(b"MemTotal:")
    summary = {
        "txprobe_expected": count,
        "prompts_observed": stdout.count(PROMPT),
        "meminfo_headers_observed": meminfo_count,
        "trace_auditor_exit": audit.returncode,
        "bridge_exit": proc.returncode,
        "elapsed_seconds": round(time.monotonic() - started, 3),
        "startup_sync": startup_sync,
        "failure": failure,
        "files": [transcript.name, "terminal-output.txt", trace.name,
                  audit_file.name],
    }
    (output_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if os.geteuid() == 0 and "SUDO_UID" in os.environ and "SUDO_GID" in os.environ:
        owner = int(os.environ["SUDO_UID"])
        group = int(os.environ["SUDO_GID"])
        for path in output_dir.iterdir():
            os.chown(path, owner, group)
        os.chown(output_dir, owner, group)
    print(f"saved USB session evidence under {output_dir}")
    print(f"txprobe exact count: auditor exit {audit.returncode}; "
          f"meminfo headers: {meminfo_count}")
    return 0 if failure is None and audit.returncode == 0 and meminfo_count == 1 else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bridge", type=Path,
                        default=ROOT / "build/out/mt6261-usb-serial/host-tools/usb_serial_terminal")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--count", type=int, default=10)
    parser.add_argument("--timeout", type=float, default=60.0,
                        help="maximum seconds to wait for each response (default: 60)")
    args = parser.parse_args()
    try:
        return run(args.bridge.resolve(), args.output_dir.resolve(),
                   args.count, args.timeout)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f"usb_serial_regression: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
