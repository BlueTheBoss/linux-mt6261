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
        if key in fields:
            raise ValueError(f"duplicate lavtime completion field: {key}")
        fields[key] = int(value)
    required = {"samples", "gpt4_wraps_observed", "total_monotonic_ns",
                "total_realtime_ns", "total_uptime_ns"}
    if not required.issubset(fields):
        raise ValueError(f"lavtime completion line missing fields: {sorted(required - fields.keys())}")
    if not 1 <= fields["samples"] <= 3600:
        raise ValueError("lavtime sample count outside 1..3600")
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
    requested = re.fullmatch(r"(?:/bin/)?lavtime\s+(\d+)", command.strip())
    if requested and int(requested.group(1)) != done["samples"]:
        raise ValueError("guest sample count differs from requested count")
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

    # Each sample ends before its line is formatted and sent. The next
    # sample starts after that work, so summing sleeps alone omits the gaps.
    samples: list[tuple[int, dict[str, int]]] = []
    malformed = 0
    for timed in host_timed_lines or []:
        line = str(timed.get("line", ""))
        if not line.startswith("LAVTIME-SAMPLE "):
            continue
        fields: dict[str, int] = {}
        for token in line.split()[1:]:
            key, separator, value = token.partition("=")
            if key in fields:
                fields.clear()
                break
            if separator and key == "gpt4_end" and re.fullmatch(r"0x[0-9a-fA-F]{1,8}", value):
                fields[key] = int(value, 16)
            elif separator and re.fullmatch(r"-?[0-9]+", value):
                fields[key] = int(value)
        if "index" in fields and fields.get("monotonic_elapsed_ns", -1) >= 0:
            samples.append((int(timed["host_monotonic_ns"]), fields))
        else:
            malformed += 1
    if host_timed_lines is not None:
        indices = [fields["index"] for _, fields in samples]
        complete = not malformed and indices == list(range(1, done["samples"] + 1))
        comparison = {
            "sample_lines_received": len(samples),
            "guest_reported_sample_count": done["samples"],
            "all_guest_sample_lines_received": complete,
            "received_indices": indices,
            "malformed_sample_lines": malformed,
            "host_sample_receipt_ns": [received for received, _ in samples],
            "batched_intervals": sum(a[0] == b[0] for a, b in zip(samples, samples[1:])),
            "interpretation": (
                "Residual includes USB serial latency/jitter and line batching; "
                "no transport correction is applied."
            ),
        }
        report["sample_transport_comparison"] = comparison
        if complete and len(samples) >= 2:
            host_span = samples[-1][0] - samples[0][0]
            sleep_sum = sum(fields["monotonic_elapsed_ns"] for _, fields in samples[1:])
            comparison.update({
                "host_first_sample_received_ns": samples[0][0],
                "host_last_sample_received_ns": samples[-1][0],
                "host_sample_span_ns": host_span,
                "guest_aligned_interval_sum_ns": sleep_sum,
            })
            ends = [fields.get("monotonic_end_ns") for _, fields in samples]
            if (host_span > 0 and all(a[0] <= b[0] for a, b in zip(samples, samples[1:]))
                    and all(end is not None for end in ends)
                    and all(a < b for a, b in zip(ends, ends[1:]))):
                guest_span = ends[-1] - ends[0]
                comparison["guest_sample_span_ns"] = guest_span
                comparison["guest_inter_sample_gap_ns"] = guest_span - sleep_sum
                comparison["host_minus_guest_aligned_ns"] = host_span - guest_span
                comparison["guest_minus_host_ppm"] = round(
                    (guest_span - host_span) * 1_000_000 / host_span, 3)
                for field, name in (("gpt4_end", "gpt4_ticks"), ("gpt1_irq_end", "gpt1_irqs")):
                    values = [fields.get(field) for _, fields in samples]
                    if all(value is not None and 0 <= value <= 0xffffffff for value in values):
                        # Accumulate consecutive 32-bit deltas across rollovers.
                        # The sampling interval must be shorter than a full wrap.
                        count = sum((b - a) & 0xffffffff for a, b in zip(values, values[1:]))
                        comparison[name + "_across_sample_span"] = count
                        comparison[name + "_per_host_second"] = round(count * 1e9 / host_span, 3)
                for field in ("realtime_end_ns", "uptime_end_ns"):
                    if all(field in fields for _, fields in samples):
                        span = samples[-1][1][field] - samples[0][1][field]
                        comparison["guest_" + field.replace("_end_ns", "_span_ns")] = span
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
            now_ns = time.monotonic_ns()
            if not data:
                raise OSError("serial connection closed before LAVTIME-DONE")
            decoded = data.decode("utf-8", errors="replace")
            chunks.append(decoded)
            print(decoded, end="", flush=True)
            line_buffer += decoded
            complete_lines = line_buffer.split("\n")
            line_buffer = complete_lines.pop()
            for line in complete_lines:
                clean_line = line.rstrip("\r")
                if clean_line.startswith(("LAVTIME-SAMPLE ", "LAVTIME-DONE ")):
                    timed_lines.append({"line": clean_line,
                                        "host_monotonic_ns": now_ns})
            if any(line.rstrip("\r").startswith("LAVTIME-DONE ") for line in complete_lines):
                host_end_ns = now_ns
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
