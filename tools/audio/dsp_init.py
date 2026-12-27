#!/usr/bin/env python3
"""Classify a bounded, offline DSP startup snapshot. Never accesses hardware."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

try:
    from dsp_selector import stock_word
    from dsp_load import LoadValidationError, required_segments, validate_load
except ImportError:  # package import
    from .dsp_selector import stock_word
    from .dsp_load import LoadValidationError, required_segments, validate_load

MAX_SNAPSHOT_BYTES = 65536
MAX_LOG_ENTRIES = 128
MAX_LOG_TEXT = 256
EXPECTED_PCM = ("INIT", "READY", "START", "RUNNING")
EXPECTED_EVENT_KEY = 5
EXPECTED_CALLBACK = 0xF03037B1


def _exact_keys(obj: Any, keys: set[str], label: str) -> dict[str, Any]:
    if not isinstance(obj, dict) or set(obj) != keys:
        raise ValueError(f"{label} fields must be exactly: {', '.join(sorted(keys))}")
    return obj


def _nullable_int(value: Any, label: str, maximum: int = 0xFFFFFFFF) -> int | None:
    if value is None:
        return None
    if type(value) is not int or not 0 <= value <= maximum:
        raise ValueError(f"{label} must be null or integer in range")
    return value


def _nullable_result(value: Any, label: str) -> int | None:
    if value is None:
        return None
    if type(value) is not int or not -(1 << 31) <= value <= 0xFFFFFFFF:
        raise ValueError(f"{label} must be null or a 32-bit result")
    return value


def _nullable_bool(value: Any, label: str) -> bool | None:
    if value is None or type(value) is bool:
        return value
    raise ValueError(f"{label} must be null or boolean")


def _nullable_text(value: Any, label: str) -> str | None:
    if value is None or (isinstance(value, str) and len(value) <= MAX_LOG_TEXT):
        return value
    raise ValueError(f"{label} must be null or text of at most {MAX_LOG_TEXT} characters")


def _segment_rows(value: Any) -> tuple[tuple[int, int, int], ...] | None:
    if value is None:
        return None
    if not isinstance(value, list) or len(value) > 32:
        raise ValueError("load.segments must be a list of at most 32 segment keys")
    rows = []
    for row in value:
        if (not isinstance(row, list) or len(row) != 3
                or any(type(n) is not int or n < 0 or n > 0xFFFFFFFF for n in row)):
            raise ValueError("each load segment must be [selector, bank, table_va] integers")
        rows.append(tuple(row))
    return tuple(rows)


def _validate_snapshot(snapshot: Any) -> dict[str, Any]:
    s = _exact_keys(snapshot, {"selector", "initialization", "load", "handshake",
                               "selector_word", "task_registration", "event", "irq_ack_error",
                               "timeout_reason", "dsp_state", "pcm_state",
                               "observation_log"}, "snapshot")
    selector = _nullable_int(s["selector"], "selector")
    init = _exact_keys(s["initialization"], {"stage", "result"}, "initialization")
    stage = _nullable_text(init["stage"], "initialization.stage")
    init_result = _nullable_result(init["result"], "initialization.result")
    load = _exact_keys(s["load"], {"result", "segments"}, "load")
    load_result = _nullable_result(load["result"], "load.result")
    segments = _segment_rows(load["segments"])
    handshake = _exact_keys(s["handshake"], {"expected", "observed"}, "handshake")
    def ack_pair(value: Any, label: str) -> list[int | None] | None:
        if value is None:
            return None
        if not isinstance(value, list) or len(value) != 2:
            raise ValueError(f"{label} must be null or two acknowledgement checkpoints")
        return [_nullable_int(n, label, 0xFFFF) for n in value]

    handshake_expected = ack_pair(handshake["expected"], "handshake.expected")
    handshake_observed = ack_pair(handshake["observed"], "handshake.observed")
    selector_word = _exact_keys(s["selector_word"], {"observed"}, "selector_word")
    selector_word_observed = _nullable_int(selector_word["observed"], "selector_word.observed", 0xFFFF)
    task = _exact_keys(s["task_registration"], {"expected", "observed"}, "task_registration")
    task_expected = _nullable_bool(task["expected"], "task_registration.expected")
    task_observed = _nullable_bool(task["observed"], "task_registration.observed")
    event = _exact_keys(s["event"], {"expected_key", "observed_key", "expected_callback",
                                      "observed_callback", "delivered"}, "event")
    key_expected = _nullable_int(event["expected_key"], "event.expected_key", 0xFFFF)
    key_observed = _nullable_int(event["observed_key"], "event.observed_key", 0xFFFF)
    callback_expected = _nullable_int(event["expected_callback"], "event.expected_callback")
    callback_observed = _nullable_int(event["observed_callback"], "event.observed_callback")
    delivered = _nullable_bool(event["delivered"], "event.delivered")
    irq_error = _nullable_text(s["irq_ack_error"], "irq_ack_error")
    timeout = _nullable_text(s["timeout_reason"], "timeout_reason")
    dsp_state = _nullable_text(s["dsp_state"], "dsp_state")
    pcm_state = s["pcm_state"]
    if pcm_state is not None and (not isinstance(pcm_state, list) or len(pcm_state) > 16
                                  or any(v not in EXPECTED_PCM for v in pcm_state)):
        raise ValueError("pcm_state must be null or a list of up to 16 recognized states")
    log = s["observation_log"]
    if not isinstance(log, list) or len(log) > MAX_LOG_ENTRIES:
        raise ValueError(f"observation_log must be a list of at most {MAX_LOG_ENTRIES} strings")
    if any(not isinstance(v, str) or len(v) > MAX_LOG_TEXT for v in log):
        raise ValueError("observation_log entries must be bounded strings")
    return {"selector": selector, "stage": stage, "init_result": init_result,
            "load_result": load_result, "segments": segments,
            "handshake_expected": handshake_expected, "handshake_observed": handshake_observed,
            "selector_word_observed": selector_word_observed,
            "task_expected": task_expected, "task_observed": task_observed,
            "key_expected": key_expected, "key_observed": key_observed,
            "callback_expected": callback_expected, "callback_observed": callback_observed,
            "delivered": delivered, "irq_error": irq_error, "timeout": timeout,
            "dsp_state": dsp_state, "pcm_state": pcm_state, "log": log}


def classify(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Return a JSON-safe diagnosis, failing closed on unknown or inconsistent data."""
    v = _validate_snapshot(snapshot)
    reasons: list[str] = []
    expected_word = None
    load_status = "UNKNOWN"
    missing: list[list[int]] = []
    if v["selector"] is None:
        reasons.append("selector unknown")
    else:
        try:
            expected_word = stock_word(v["selector"])
            if v["selector"] != 24:
                reasons.append("PCM open at F03038BA expects selector 24")
            required = required_segments(v["selector"])
            if v["segments"] is not None:
                missing = [list(key) for key in required if key not in v["segments"]]
            if v["load_result"] is None:
                reasons.append("load result unknown")
            elif v["load_result"] != 0:
                load_status = "INVALID"
                reasons.append(f"load validation failed: selector {v['selector']}: nonzero load result {v['load_result']}")
            elif v["segments"] is None:
                reasons.append("loaded segments unknown")
            else:
                try:
                    validate_load(v["selector"], v["segments"], v["load_result"])
                    load_status = "VALID"
                except LoadValidationError as exc:
                    load_status = "INVALID"
                    reasons.append(f"load validation failed: {exc}")
        except ValueError as exc:
            reasons.append(f"selector/load unsupported: {exc}")
    if v["init_result"] is None or not v["stage"]:
        reasons.append("initialization result or stage unknown")
    elif v["init_result"] != 0:
        reasons.append("initialization failed")
    if v["handshake_expected"] is None or v["handshake_observed"] is None:
        reasons.append("handshake unknown")
    elif v["handshake_expected"] != [0x8888, 0x8888]:
        reasons.append("handshake expected values must be two stock 0x8888 checkpoints")
    else:
        for phase, observed in enumerate(v["handshake_observed"], 1):
            if observed is None:
                reasons.append(f"handshake {phase} unknown")
            elif observed != 0x8888:
                reasons.append(f"handshake {phase} mismatch")
    if v["selector"] is not None and v["selector_word_observed"] is None:
        reasons.append("selector request word unknown")
    elif v["selector"] is not None and expected_word != v["selector_word_observed"]:
        reasons.append("selector request word mismatch")
    if v["task_expected"] is None or v["task_observed"] is None:
        reasons.append("task registration unknown")
    elif v["task_expected"] != v["task_observed"] or not v["task_observed"]:
        reasons.append("task registration mismatch")
    for actual_key, expected_key, label in ((v["key_observed"], v["key_expected"], "event key"),
                                             (v["callback_observed"], v["callback_expected"], "callback")):
        if actual_key is None or expected_key is None:
            reasons.append(f"{label} unknown")
        elif actual_key != expected_key:
            reasons.append(f"{label} mismatch")
    if v["key_expected"] is not None and v["key_expected"] != EXPECTED_EVENT_KEY:
        reasons.append("event key differs from stock key 5")
    if v["callback_expected"] is not None and v["callback_expected"] != EXPECTED_CALLBACK:
        reasons.append("callback differs from stock callback 0xF03037B1")
    if v["delivered"] is None:
        reasons.append("event delivery unknown")
    elif not v["delivered"]:
        reasons.append("event not delivered")
    if v["irq_error"] is None:
        reasons.append("IRQ acknowledgement status unknown")
    elif v["irq_error"]:
        reasons.append("IRQ acknowledgement error reported")
    if v["timeout"] is None:
        reasons.append("timeout status unknown")
    elif v["timeout"] != "none":
        reasons.append("timeout: " + v["timeout"])
    states = v["pcm_state"]
    if states is None:
        reasons.append("PCM state unknown")
        observed_pcm = None
    else:
        observed_pcm = list(states)
        index = 0
        for state in states:
            if index < len(EXPECTED_PCM) and state == EXPECTED_PCM[index]:
                index += 1
            elif index == 0 or state != EXPECTED_PCM[index - 1]:
                reasons.append("PCM state sequence skipped or regressed")
                break
        if index != len(EXPECTED_PCM):
            reasons.append("PCM state sequence incomplete; READY is never inferred")
    if v["dsp_state"] != "running":
        reasons.append("DSP running observation absent")
    return {"status": "TRACE_CONSISTENT" if not reasons else "FAIL", "hardware_success": False,
            "initialization_stage": v["stage"], "initialization_result": v["init_result"],
            "load_result": v["load_result"], "load_validation": load_status,
            "load_error": next((r for r in reasons if r.startswith("load validation")), None),
            "selector": v["selector"], "segments": v["segments"],
            "missing_segments": missing if v["segments"] is not None else None, "handshake": {"expected": v["handshake_expected"],
            "observed": v["handshake_observed"]}, "task_registration": {"expected": v["task_expected"],
            "observed": v["task_observed"]}, "event": {"expected_key": v["key_expected"],
            "observed_key": v["key_observed"], "expected_callback": v["callback_expected"],
            "observed_callback": v["callback_observed"], "delivered": v["delivered"]},
            "irq_ack_error": v["irq_error"], "timeout_reason": v["timeout"],
            "dsp_state": v["dsp_state"], "pcm_state": observed_pcm,
            "expected_selector_word": expected_word,
            "observed_selector_word": v["selector_word_observed"],
            "observation_log": v["log"], "reasons": reasons}


def unique_fields(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"duplicate field: {key}")
        obj[key] = value
    return obj


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, help="bounded offline JSON snapshot")
    args = parser.parse_args(argv)
    try:
        if args.snapshot.stat().st_size > MAX_SNAPSHOT_BYTES:
            raise ValueError(f"snapshot exceeds {MAX_SNAPSHOT_BYTES} bytes")
        with args.snapshot.open("rb") as stream:
            data = stream.read(MAX_SNAPSHOT_BYTES + 1)
        if len(data) > MAX_SNAPSHOT_BYTES:
            raise ValueError(f"snapshot exceeds {MAX_SNAPSHOT_BYTES} bytes")
        snapshot = json.loads(data.decode("utf-8"), object_pairs_hook=unique_fields)
        result = classify(snapshot)
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError, RecursionError) as exc:
        print(json.dumps({"status": "INVALID", "error": str(exc)}, sort_keys=True))
        return 2
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return 0 if result["status"] == "TRACE_CONSISTENT" else 3


if __name__ == "__main__":
    raise SystemExit(main())
