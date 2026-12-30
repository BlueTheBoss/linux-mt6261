#!/usr/bin/env python3
"""Capture lavtime output and independently time it with the host monotonic clock."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import select
import sys
import termios
import time
import tty


def parse_done_line(line: str) -> dict[str, int] | None:
    if not line.startswith("LAVTIME-DONE "):
        return None
    fields: dict[str, int] = {}
    for token in line.split()[1:]:
        key, separator, value = token.partition("=")
        if not separator or not re.fullmatch(r"-?[0-9]+", value):
            raise ValueError(f"invalid lavtime completion field: {token!r}")
        fields[key] = int(value)
    required = {"samples", "gpt4_wraps_observed", "total_monotonic_ns",
                "total_realtime_ns", "total_uptime_ns"}
    if not required.issubset(fields):
        raise ValueError(f"lavtime completion line missing fields: {sorted(required - fields.keys())}")
    return fields


def make_report(device: str, command: str, output: str,
                host_start_ns: int, host_end_ns: int,
                host_start_wall_ns: int, host_end_wall_ns: int,
                host_timed_lines: list[dict[str, int | str]] | None = None,
                host_command_write_complete_ns: int | None = None) -> dict:
    done = None
    for line in output.splitlines():
        parsed = parse_done_line(line)
        if parsed is not None:
            done = parsed
            break
    if done is None:
        raise ValueError("guest did not emit LAVTIME-DONE")
    host_elapsed = host_end_ns - host_start_ns
    report = {
        "schema": "lavos-host-timing-capture-v1",
        "device": device,
        "command": command,
        "host_start_monotonic_ns": host_start_ns,
        "host_end_monotonic_ns": host_end_ns,
        "host_elapsed_ns": host_elapsed,
        "host_start_wall_ns": host_start_wall_ns,
        "host_end_wall_ns": host_end_wall_ns,
        "guest": done,
        "host_minus_guest_monotonic_ns": host_elapsed - done["total_monotonic_ns"],
        "hardware_verified": False,
        "transcript": output,
    }
    if host_command_write_complete_ns is not None:
        report["host_command_write_complete_ns"] = host_command_write_complete_ns
        report["host_command_write_ns"] = host_command_write_complete_ns - host_start_ns

    # Compare matching per-sample endpoints as well as the whole command. The
    # guest's first sample has no corresponding host interval; summing samples
    # 2..N aligns with the host span from first sample line to last sample line.
    samples: list[tuple[int, int]] = []
    for timed in host_timed_lines or []:
        line = str(timed.get("line", ""))
        if not line.startswith("LAVTIME-SAMPLE "):
            continue
        fields: dict[str, int] = {}
        for token in line.split()[1:]:
            key, separator, value = token.partition("=")
            if separator and re.fullmatch(r"-?[0-9]+", value):
                fields[key] = int(value)
        if "index" in fields and "monotonic_elapsed_ns" in fields:
            samples.append((int(timed["host_monotonic_ns"]),
                            fields["monotonic_elapsed_ns"]))
    if samples:
        guest_aligned = sum(elapsed for _, elapsed in samples[1:])
        host_aligned = samples[-1][0] - samples[0][0]
        report["sample_transport_comparison"] = {
            "sample_lines_received": len(samples),
            "guest_reported_sample_count": done["samples"],
            "all_guest_sample_lines_received": len(samples) == done["samples"],
            "host_first_sample_received_ns": samples[0][0],
            "host_last_sample_received_ns": samples[-1][0],
            "host_sample_span_ns": host_aligned,
            "guest_aligned_interval_sum_ns": guest_aligned,
            "host_minus_guest_aligned_ns": host_aligned - guest_aligned,
            "interpretation": (
                "Residual includes USB serial latency/jitter and line batching; "
                "no transport correction is applied."
            ),
        }
    return report


def capture(device: str, command: str, timeout_seconds: float) -> dict:
    fd = os.open(device, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    try:
        tty.setraw(fd, termios.TCSANOW)
        attrs = termios.tcgetattr(fd)
        attrs[4] = termios.B115200
        attrs[5] = termios.B115200
        termios.tcsetattr(fd, termios.TCSANOW, attrs)
        host_start_ns = time.monotonic_ns()
        host_start_wall_ns = time.time_ns()
        payload = (command.rstrip("\r\n") + "\n").encode("ascii")
        sent = 0
        while sent < len(payload):
            sent += os.write(fd, payload[sent:])
        host_command_write_complete_ns = time.monotonic_ns()

        chunks: list[str] = []
        timed_lines: list[dict[str, int | str]] = []
        line_buffer = ""
        deadline = time.monotonic() + timeout_seconds
        while time.monotonic() < deadline:
            ready, _, _ = select.select([fd], [], [], min(0.5, deadline - time.monotonic()))
            if not ready:
                continue
            data = os.read(fd, 4096)
            if not data:
                continue
            decoded = data.decode("utf-8", errors="replace")
            chunks.append(decoded)
            print(decoded, end="", flush=True)
            line_buffer += decoded
            complete_lines = line_buffer.split("\n")
            line_buffer = complete_lines.pop()
            now_ns = time.monotonic_ns()
            for line in complete_lines:
                clean_line = line.rstrip("\r")
                if clean_line.startswith(("LAVTIME-SAMPLE ", "LAVTIME-DONE ")):
                    timed_lines.append({"line": clean_line,
                                        "host_monotonic_ns": now_ns})
            if any(line.rstrip("\r").startswith("LAVTIME-DONE ") for line in complete_lines):
                host_end_ns = time.monotonic_ns()
                host_end_wall_ns = time.time_ns()
                return make_report(device, command, "".join(chunks), host_start_ns,
                                   host_end_ns, host_start_wall_ns, host_end_wall_ns,
                                   timed_lines, host_command_write_complete_ns)
        raise TimeoutError(f"no LAVTIME-DONE marker within {timeout_seconds:g} seconds")
    finally:
        os.close(fd)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("device", help="USB gadget serial device, such as /dev/ttyACM0")
    parser.add_argument("--command", default="/bin/lavtime 180")
    parser.add_argument("--timeout", type=float, default=240.0)
    parser.add_argument("--json", type=Path, help="write the structured host comparison")
    args = parser.parse_args(argv)
    if args.timeout <= 0:
        parser.error("--timeout must be positive")
    try:
        report = capture(args.device, args.command, args.timeout)
    except (OSError, TimeoutError, ValueError) as exc:
        print(f"timing capture failed: {exc}", file=sys.stderr)
        return 1
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("HOST-LAVTIME-COMPARISON " + json.dumps({
        "host_elapsed_ns": report["host_elapsed_ns"],
        "guest_monotonic_ns": report["guest"]["total_monotonic_ns"],
        "host_minus_guest_monotonic_ns": report["host_minus_guest_monotonic_ns"],
        "hardware_verified": False,
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
