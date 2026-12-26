#!/usr/bin/env python3
"""Analyze named MT6261 DSP audio checkpoints from bounded offline JSONL.

Input fields follow `firmware/hal/audio_pcm.h:6-33` and
`firmware/hal/audio_pcm.c:775-811` in the pinned legacy tree. No device access.
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from typing import Any, Iterable, TextIO

MAX_LINE_BYTES = 8192
MAX_LINES = 2048
MAX_ELAPSED_MS = 86_400_000
PCM_STATES = ("IDLE", "INIT", "READY", "START", "RUNNING", "ABORT")
EVENT_FIELDS = {
    "boot_ack": {"ack"},
    "pcm_state": {"pcm_ctrl"},
    "ring_geometry": {"bank", "offset_words", "frame_samples"},
    "cursor": {"cursor_words"},
    "source_error": {"message"},
}
RAW_KEYS = {"addr", "address", "mmio", "register", "reg", "raw_read", "raw_write"}


@dataclass
class Event:
    seq: int
    elapsed_ms: int
    kind: str
    data: dict[str, Any]


@dataclass
class Trace:
    events: list[Event] = field(default_factory=list)
    boot_ack: bool | None = None
    negative_ack_seen: bool = False
    boot_ack_ms: int | None = None
    pcm_states: list[tuple[int, str]] = field(default_factory=list)
    geometries: list[tuple[int, tuple[int, int, int]]] = field(default_factory=list)
    cursors: list[tuple[int, int]] = field(default_factory=list)
    source_errors: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    line_count: int = 0
    first_elapsed_ms: int | None = None
    last_elapsed_ms: int | None = None


def _integer(value: Any, label: str, minimum: int, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{label} must be an integer")
    if not minimum <= value <= maximum:
        raise ValueError(f"{label} outside {minimum}..{maximum}")
    return value


def _read_physical_line(stream: TextIO) -> tuple[str, bool]:
    """Read at most limit+1 chars; drain an overlong physical line in chunks."""
    line = stream.readline(MAX_LINE_BYTES + 1)
    if line == "":
        return "", False
    too_long = len(line.encode("utf-8")) > MAX_LINE_BYTES
    if too_long and not line.endswith("\n"):
        for _ in range(2):
            tail = stream.readline(MAX_LINE_BYTES + 1)
            if tail == "" or tail.endswith("\n"):
                break
        else:
            raise ValueError("excessive line length")
    return line, too_long


def parse_jsonl(stream: TextIO) -> Trace:
    trace = Trace()
    last_time: int | None = None
    while True:
        try:
            line, too_long = _read_physical_line(stream)
        except ValueError as exc:
            trace.errors.append(str(exc))
            break
        if line == "":
            break
        trace.line_count += 1
        line_no = trace.line_count
        if line_no > MAX_LINES:
            trace.errors.append(f"line limit {MAX_LINES} exceeded")
            break
        if too_long:
            trace.errors.append(f"line {line_no}: line exceeds {MAX_LINE_BYTES} bytes")
            continue
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
            if not isinstance(obj, dict):
                raise ValueError("record must be a JSON object")
            if any(not isinstance(key, str) for key in obj):
                raise ValueError("object keys must be strings")
            raw = RAW_KEYS.intersection(key.lower() for key in obj)
            if raw:
                raise ValueError("raw register fields are not accepted")
            elapsed = _integer(obj.get("elapsed_ms"), "elapsed_ms", 0, MAX_ELAPSED_MS)
            if last_time is not None and elapsed < last_time:
                raise ValueError("elapsed_ms must be nondecreasing")
            event = obj.get("event")
            if not isinstance(event, str) or event not in EVENT_FIELDS:
                raise ValueError("unknown event type")
            expected = {"elapsed_ms", "event"} | EVENT_FIELDS[event]
            if set(obj) != expected:
                raise ValueError(f"{event} fields must be exactly {', '.join(sorted(expected))}")

            data: dict[str, Any]
            if event == "boot_ack":
                ack = obj["ack"]
                if not isinstance(ack, bool):
                    raise ValueError("ack must be boolean")
                data = {"ack": ack}
            elif event == "pcm_state":
                state = obj["pcm_ctrl"]
                if not isinstance(state, str) or state not in PCM_STATES:
                    raise ValueError("pcm_ctrl must be one of " + ", ".join(PCM_STATES))
                data = {"pcm_ctrl": state}
            elif event == "ring_geometry":
                data = {
                    "bank": _integer(obj["bank"], "bank", 0, 15),
                    "offset_words": _integer(obj["offset_words"], "offset_words", 0, 0x3FFF),
                    "frame_samples": _integer(obj["frame_samples"], "frame_samples", 0, 0x3FFF),
                }
            elif event == "cursor":
                data = {"cursor_words": _integer(obj["cursor_words"], "cursor_words", 0, 0xFFFF)}
            else:
                message = obj["message"]
                if not isinstance(message, str) or not message or len(message) > 512:
                    raise ValueError("message must be a nonempty string of at most 512 characters")
                data = {"message": message}

            last_time = elapsed
            if trace.first_elapsed_ms is None:
                trace.first_elapsed_ms = elapsed
            trace.last_elapsed_ms = elapsed
            seq = len(trace.events)
            trace.events.append(Event(seq, elapsed, event, data))
            if event == "boot_ack":
                trace.boot_ack = data["ack"]
                trace.negative_ack_seen |= not data["ack"]
                if data["ack"] and trace.boot_ack_ms is None:
                    trace.boot_ack_ms = elapsed
            elif event == "pcm_state":
                trace.pcm_states.append((elapsed, data["pcm_ctrl"]))
            elif event == "ring_geometry":
                trace.geometries.append((elapsed, (data["bank"], data["offset_words"], data["frame_samples"])))
            elif event == "cursor":
                trace.cursors.append((elapsed, data["cursor_words"]))
            elif event == "source_error":
                trace.source_errors.append(data["message"])
        except (RecursionError, ValueError) as exc:
            trace.errors.append(f"line {line_no}: {exc}")
    return trace


def _timeline(trace: Trace, timeout_ms: int) -> dict[str, Any]:
    stage = 0  # 0 idle/unstarted, 1 INIT, 2 READY, 3 START, 4 RUNNING
    init_ms: int | None = None
    running_ms: int | None = None
    init_seq: int | None = None
    running_seq: int | None = None
    geometry: tuple[int, int, int] | None = None
    geometry_seq: int | None = None
    cursor_values: list[int] = []
    latest_geometry: tuple[int, int, int] | None = None

    for event in trace.events:
        if event.kind == "pcm_state":
            state = event.data["pcm_ctrl"]
            if state in ("IDLE", "ABORT"):
                stage, init_ms, running_ms, init_seq, running_seq = 0, None, None, None, None
                geometry, geometry_seq, cursor_values = None, None, []
            elif state == "INIT":
                if stage != 1:
                    stage, init_ms, running_ms, init_seq, running_seq = 1, event.elapsed_ms, None, event.seq, None
                    geometry, geometry_seq, cursor_values = None, None, []
            elif state == "READY" and stage == 1:
                stage = 2
            elif state == "START" and stage == 2:
                stage = 3
            elif state == "RUNNING" and stage == 3:
                stage, running_ms, running_seq = 4, event.elapsed_ms, event.seq
            elif (stage == 2 and state == "READY") or (stage == 3 and state == "START") or (stage == 4 and state == "RUNNING"):
                pass  # repeated checkpoint for current state
            else:
                stage, init_ms, running_ms, init_seq, running_seq = 0, None, None, None, None
                geometry, geometry_seq, cursor_values = None, None, []
        elif event.kind == "ring_geometry":
            latest_geometry = (event.data["bank"], event.data["offset_words"], event.data["frame_samples"])
            if init_seq is not None and event.seq > init_seq:
                geometry, geometry_seq, cursor_values = latest_geometry, event.seq, []
            else:
                geometry, geometry_seq, cursor_values = None, None, []
        elif event.kind == "cursor":
            value = event.data["cursor_words"]
            if (stage == 4 and running_seq is not None and geometry_seq is not None
                    and geometry is not None and geometry[2] > 0
                    and event.seq > running_seq and event.seq > geometry_seq):
                cursor_values.append(value)

    cursor_moved = len(set(cursor_values)) > 1
    geometry_valid = geometry is not None and geometry[2] > 0 and geometry_seq is not None
    candidate = (
        stage == 4 and init_ms is not None and running_ms is not None
        and running_ms - init_ms < timeout_ms and geometry_valid and cursor_moved
    )
    elapsed = trace.last_elapsed_ms
    timeout_stage = None
    if not candidate and elapsed is not None:
        if stage in (1, 2, 3) and init_ms is not None and elapsed - init_ms >= timeout_ms:
            timeout_stage = "pcm_init_to_ready" if stage == 1 else "pcm_init_to_running"
        elif stage == 4 and init_ms is not None and running_ms is not None:
            if running_ms - init_ms >= timeout_ms:
                timeout_stage = "pcm_init_to_running"
            elif not cursor_moved and elapsed - running_ms >= timeout_ms:
                timeout_stage = "pcm_cursor_progress"
        elif trace.first_elapsed_ms is not None:
            origin = trace.boot_ack_ms if trace.boot_ack_ms is not None else trace.first_elapsed_ms
            if elapsed - origin >= timeout_ms:
                timeout_stage = "pcm_init" if trace.boot_ack is True else "boot_ack"
    return {
        "candidate": candidate,
        "stage": stage,
        "init_duration_ms": None if init_ms is None or running_ms is None else running_ms - init_ms,
        "init_wait_ms": None if init_ms is None or elapsed is None else elapsed - init_ms,
        "running_wait_ms": None if running_ms is None or elapsed is None else elapsed - running_ms,
        "latest_geometry": latest_geometry,
        "geometry_valid_for_attempt": bool(geometry_valid),
        "cursor_values_after_run_and_geometry": cursor_values,
        "cursor_moved": cursor_moved,
        "timeout_stage": timeout_stage,
    }


def analyze(trace: Trace, timeout_ms: int = 50) -> dict[str, Any]:
    timeout_ms = _integer(timeout_ms, "timeout_ms", 1, MAX_ELAPSED_MS)
    timeline = _timeline(trace, timeout_ms)
    candidate = timeline["candidate"] and not trace.errors and not trace.source_errors and not trace.negative_ack_seen and trace.boot_ack is True
    timed_out = timeline["timeout_stage"] is not None

    if trace.errors:
        status = "INPUT_ERROR"
    elif trace.source_errors:
        status = "SOURCE_ERROR"
    elif trace.negative_ack_seen:
        status = "BOOT_ACK_NEGATIVE"
    elif candidate:
        status = "START_SEQUENCE_CANDIDATE"
    elif timeline["timeout_stage"] == "pcm_init_to_ready":
        status = "STUCK_INIT"
    elif timeline["geometry_valid_for_attempt"] and not timeline["cursor_moved"]:
        status = "GEOMETRY_WITHOUT_CONSUMPTION"
    elif trace.boot_ack is True and not trace.pcm_states:
        status = "BOOT_ACK_ONLY"
    elif timed_out:
        status = "TIMED_OUT"
    elif trace.line_count == 0:
        status = "EMPTY_TRACE"
    else:
        status = "INCOMPLETE"

    if trace.errors:
        code = 2
    elif trace.source_errors:
        code = 4
    elif timed_out:
        code = 3
    else:
        code = 0
    states_seen = [state for _, state in trace.pcm_states]
    return {
        "schema": "mt6261-dsp-trace-analysis-v1",
        "status": status,
        "exit_code": code,
        "hardware_success": False,
        "interpretation": "offline checkpoint classification only; no audible-output claim",
        "dependencies": {
            "dsp_boot_ack": "negative" if trace.negative_ack_seen else ("observed" if trace.boot_ack is True else "unknown"),
            "pcm_control": "observed" if states_seen else "unknown",
            "ring_geometry": "nonzero_current_attempt" if timeline["geometry_valid_for_attempt"] else ("stale_or_zero" if trace.geometries else "unknown"),
            "cursor_progress": "observed_after_run_and_geometry" if timeline["cursor_moved"] else ("not_observed_after_run_and_geometry" if trace.cursors else "unknown"),
            "analog_output": "not_measured",
        },
        "observed": {
            "boot_ack": trace.boot_ack,
            "pcm_states": states_seen,
            "latest_geometry": None if timeline["latest_geometry"] is None else {
                "bank": timeline["latest_geometry"][0],
                "offset_words": timeline["latest_geometry"][1],
                "frame_samples": timeline["latest_geometry"][2],
            },
            "cursor_words": [value for _, value in trace.cursors],
            "elapsed_ms": trace.last_elapsed_ms,
            "line_count": trace.line_count,
        },
        "timeout": {"threshold_ms": timeout_ms, "stage": timeline["timeout_stage"], "timed_out": timed_out},
        "source_errors": trace.source_errors,
        "input_errors": trace.errors,
        "candidate_sequence": bool(candidate),
        "limitations": [
            "A boot acknowledgement does not prove PCM task execution.",
            "Control ordering and cursor movement are only a candidate; they do not prove sample consumption or sound.",
            "No register addresses, device access, timing calibration, or analog measurements are performed here.",
        ],
    }


def _read_input(path: str) -> TextIO:
    if path == "-":
        return sys.stdin
    return open(path, "r", encoding="utf-8")


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="JSONL checkpoint file, or - for stdin")
    parser.add_argument("--timeout-ms", type=int, default=50)
    args = parser.parse_args(argv)
    if not 1 <= args.timeout_ms <= MAX_ELAPSED_MS:
        parser.error(f"--timeout-ms must be 1..{MAX_ELAPSED_MS}")
    try:
        source = _read_input(args.input)
        try:
            trace = parse_jsonl(source)
        finally:
            if source is not sys.stdin:
                source.close()
    except OSError as exc:
        print(json.dumps({"schema": "mt6261-dsp-trace-analysis-v1", "status": "INPUT_ERROR", "exit_code": 2, "input_errors": [str(exc)]}, sort_keys=True))
        return 2
    result = analyze(trace, args.timeout_ms)
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return result["exit_code"]


if __name__ == "__main__":
    raise SystemExit(main())
