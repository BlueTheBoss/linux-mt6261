import contextlib
import io
import json
import unittest
from unittest.mock import patch

from dsp_trace import MAX_LINE_BYTES, MAX_LINES, analyze, main, parse_jsonl


def trace(*records):
    return parse_jsonl(io.StringIO("".join(json.dumps(r) + "\n" for r in records)))


def good_sequence(start=0, run=4, cursor_a=10, cursor_b=20):
    return [
        {"elapsed_ms": start, "event": "boot_ack", "ack": True},
        {"elapsed_ms": start, "event": "pcm_state", "pcm_ctrl": "INIT"},
        {"elapsed_ms": start + 1, "event": "ring_geometry", "bank": 0, "offset_words": 0, "frame_samples": 512},
        {"elapsed_ms": start + 2, "event": "pcm_state", "pcm_ctrl": "READY"},
        {"elapsed_ms": start + 3, "event": "pcm_state", "pcm_ctrl": "START"},
        {"elapsed_ms": start + run, "event": "pcm_state", "pcm_ctrl": "RUNNING"},
        {"elapsed_ms": start + run + 1, "event": "cursor", "cursor_words": cursor_a},
        {"elapsed_ms": start + run + 2, "event": "cursor", "cursor_words": cursor_b},
    ]


class BoundedStream(io.StringIO):
    def __init__(self, value):
        super().__init__(value)
        self.sizes = []

    def readline(self, size=-1):
        self.sizes.append(size)
        return super().readline(size)


class DspTraceTests(unittest.TestCase):
    def test_stuck_init_times_out_with_exit_three(self):
        result = analyze(trace(
            {"elapsed_ms": 0, "event": "boot_ack", "ack": True},
            {"elapsed_ms": 1, "event": "pcm_state", "pcm_ctrl": "INIT"},
            {"elapsed_ms": 51, "event": "pcm_state", "pcm_ctrl": "INIT"},
        ), timeout_ms=50)
        self.assertEqual(result["status"], "STUCK_INIT")
        self.assertEqual(result["timeout"]["stage"], "pcm_init_to_ready")
        self.assertEqual(result["exit_code"], 3)
        self.assertFalse(result["hardware_success"])

    def test_boot_ack_only_is_not_pcm_ready_and_times_out(self):
        result = analyze(trace(
            {"elapsed_ms": 0, "event": "boot_ack", "ack": True},
            {"elapsed_ms": 80, "event": "boot_ack", "ack": True},
        ), timeout_ms=50)
        self.assertEqual(result["status"], "BOOT_ACK_ONLY")
        self.assertEqual(result["dependencies"]["pcm_control"], "unknown")
        self.assertEqual(result["dependencies"]["analog_output"], "not_measured")
        self.assertEqual(result["exit_code"], 3)

    def test_geometry_without_consumption(self):
        result = analyze(trace(
            {"elapsed_ms": 0, "event": "boot_ack", "ack": True},
            {"elapsed_ms": 0, "event": "pcm_state", "pcm_ctrl": "INIT"},
            {"elapsed_ms": 1, "event": "pcm_state", "pcm_ctrl": "READY"},
            {"elapsed_ms": 2, "event": "pcm_state", "pcm_ctrl": "START"},
            {"elapsed_ms": 3, "event": "ring_geometry", "bank": 0, "offset_words": 64, "frame_samples": 512},
            {"elapsed_ms": 5, "event": "cursor", "cursor_words": 0},
            {"elapsed_ms": 55, "event": "cursor", "cursor_words": 0},
        ), timeout_ms=50)
        self.assertEqual(result["status"], "GEOMETRY_WITHOUT_CONSUMPTION")
        self.assertEqual(result["dependencies"]["ring_geometry"], "nonzero_current_attempt")
        self.assertEqual(result["exit_code"], 3)

    def test_valid_order_and_post_geometry_cursor_motion_is_candidate_only(self):
        result = analyze(trace(*good_sequence()), timeout_ms=50)
        self.assertEqual(result["status"], "START_SEQUENCE_CANDIDATE")
        self.assertTrue(result["candidate_sequence"])
        self.assertFalse(result["hardware_success"])
        self.assertEqual(result["dependencies"]["analog_output"], "not_measured")
        self.assertEqual(result["exit_code"], 0)

    def test_abort_after_running_cancels_candidate(self):
        result = analyze(trace(
            *good_sequence(),
            {"elapsed_ms": 9, "event": "pcm_state", "pcm_ctrl": "ABORT"},
        ), timeout_ms=50)
        self.assertFalse(result["candidate_sequence"])
        self.assertNotEqual(result["status"], "START_SEQUENCE_CANDIDATE")

    def test_fresh_restart_after_abort_can_be_candidate(self):
        first = good_sequence(start=0)
        records = first + [{"elapsed_ms": 8, "event": "pcm_state", "pcm_ctrl": "ABORT"}]
        records += good_sequence(start=10, run=14, cursor_a=100, cursor_b=200)[1:]
        result = analyze(trace(*records), timeout_ms=50)
        self.assertTrue(result["candidate_sequence"])

    def test_late_running_is_timeout_not_candidate(self):
        result = analyze(trace(
            {"elapsed_ms": 0, "event": "boot_ack", "ack": True},
            {"elapsed_ms": 1, "event": "pcm_state", "pcm_ctrl": "INIT"},
            {"elapsed_ms": 2, "event": "ring_geometry", "bank": 0, "offset_words": 0, "frame_samples": 512},
            {"elapsed_ms": 3, "event": "pcm_state", "pcm_ctrl": "READY"},
            {"elapsed_ms": 4, "event": "pcm_state", "pcm_ctrl": "START"},
            {"elapsed_ms": 51, "event": "pcm_state", "pcm_ctrl": "RUNNING"},
            {"elapsed_ms": 52, "event": "cursor", "cursor_words": 1},
            {"elapsed_ms": 53, "event": "cursor", "cursor_words": 2},
        ), timeout_ms=50)
        self.assertFalse(result["candidate_sequence"])
        self.assertEqual(result["timeout"]["stage"], "pcm_init_to_running")
        self.assertEqual(result["exit_code"], 3)

    def test_cursor_motion_before_geometry_does_not_count(self):
        result = analyze(trace(
            {"elapsed_ms": 0, "event": "boot_ack", "ack": True},
            {"elapsed_ms": 0, "event": "pcm_state", "pcm_ctrl": "INIT"},
            {"elapsed_ms": 1, "event": "pcm_state", "pcm_ctrl": "READY"},
            {"elapsed_ms": 2, "event": "pcm_state", "pcm_ctrl": "START"},
            {"elapsed_ms": 3, "event": "pcm_state", "pcm_ctrl": "RUNNING"},
            {"elapsed_ms": 4, "event": "cursor", "cursor_words": 1},
            {"elapsed_ms": 5, "event": "cursor", "cursor_words": 2},
            {"elapsed_ms": 6, "event": "ring_geometry", "bank": 0, "offset_words": 0, "frame_samples": 512},
        ), timeout_ms=50)
        self.assertFalse(result["candidate_sequence"])
        self.assertEqual(result["dependencies"]["ring_geometry"], "nonzero_current_attempt")
        self.assertEqual(result["dependencies"]["cursor_progress"], "not_observed_after_run_and_geometry")

    def test_new_init_invalidates_stale_geometry_and_cursor(self):
        records = good_sequence() + [
            {"elapsed_ms": 9, "event": "pcm_state", "pcm_ctrl": "IDLE"},
            {"elapsed_ms": 10, "event": "pcm_state", "pcm_ctrl": "INIT"},
            {"elapsed_ms": 11, "event": "pcm_state", "pcm_ctrl": "READY"},
            {"elapsed_ms": 12, "event": "pcm_state", "pcm_ctrl": "START"},
            {"elapsed_ms": 13, "event": "pcm_state", "pcm_ctrl": "RUNNING"},
            {"elapsed_ms": 14, "event": "cursor", "cursor_words": 30},
            {"elapsed_ms": 15, "event": "cursor", "cursor_words": 40},
        ]
        result = analyze(trace(*records), timeout_ms=50)
        self.assertFalse(result["candidate_sequence"])
        self.assertEqual(result["dependencies"]["ring_geometry"], "stale_or_zero")

    def test_zero_geometry_invalidates_previous_geometry(self):
        result = analyze(trace(
            {"elapsed_ms": 0, "event": "pcm_state", "pcm_ctrl": "INIT"},
            {"elapsed_ms": 1, "event": "ring_geometry", "bank": 0, "offset_words": 0, "frame_samples": 512},
            {"elapsed_ms": 2, "event": "ring_geometry", "bank": 0, "offset_words": 0, "frame_samples": 0},
        ))
        self.assertEqual(result["dependencies"]["ring_geometry"], "stale_or_zero")
        self.assertNotEqual(result["status"], "GEOMETRY_WITHOUT_CONSUMPTION")

    def test_source_error_blocks_candidate_and_returns_four(self):
        result = analyze(trace(
            *good_sequence(),
            {"elapsed_ms": 9, "event": "source_error", "message": "capture source reported an error"},
        ), timeout_ms=50)
        self.assertEqual(result["status"], "SOURCE_ERROR")
        self.assertFalse(result["candidate_sequence"])
        self.assertEqual(result["exit_code"], 4)

    def test_negative_ack_blocks_candidate(self):
        records = good_sequence()
        records.insert(1, {"elapsed_ms": 0, "event": "boot_ack", "ack": False})
        result = analyze(trace(*records), timeout_ms=50)
        self.assertEqual(result["status"], "BOOT_ACK_NEGATIVE")
        self.assertFalse(result["candidate_sequence"])

    def test_input_error_blocks_candidate_and_returns_two(self):
        parsed = trace(*good_sequence())
        parsed.errors.append("line 99: invalid extra field")
        result = analyze(parsed, timeout_ms=50)
        self.assertEqual(result["status"], "INPUT_ERROR")
        self.assertFalse(result["candidate_sequence"])
        self.assertEqual(result["exit_code"], 2)

    def test_rejects_wrong_types_unknown_fields_and_nonmonotonic_time(self):
        result = analyze(trace(
            {"elapsed_ms": True, "event": "boot_ack", "ack": True},
            {"elapsed_ms": 0, "event": "pcm_state", "pcm_ctrl": "INIT", "extra": 1},
            {"elapsed_ms": 5, "event": "pcm_state", "pcm_ctrl": "INIT"},
            {"elapsed_ms": 4, "event": "pcm_state", "pcm_ctrl": "READY"},
        ))
        self.assertEqual(result["status"], "INPUT_ERROR")
        self.assertGreaterEqual(len(result["input_errors"]), 3)
        self.assertEqual(result["exit_code"], 2)

    def test_rejects_raw_mmio_fields(self):
        result = analyze(trace(
            {"elapsed_ms": 0, "event": "boot_ack", "ack": True, "address": "0x82207E0C"},
        ))
        self.assertEqual(result["status"], "INPUT_ERROR")
        self.assertEqual(result["exit_code"], 2)

    def test_bounded_readline_and_long_line_drain(self):
        stream = BoundedStream(("x" * (MAX_LINE_BYTES + 100) + "\n") + '{"elapsed_ms":0,"event":"boot_ack","ack":true}\n')
        parsed = parse_jsonl(stream)
        self.assertTrue(all(size == MAX_LINE_BYTES + 1 for size in stream.sizes))
        self.assertEqual(parsed.line_count, 2)
        self.assertEqual(len(parsed.errors), 1)
        self.assertTrue(parsed.events)

    def test_huge_line_stops_early(self):
        stream = BoundedStream("x" * (MAX_LINE_BYTES * 10))
        self.assertEqual(analyze(parse_jsonl(stream))["exit_code"], 2)
        self.assertLessEqual(len(stream.sizes), 3)

    def test_physical_line_limit_includes_whitespace(self):
        parsed = parse_jsonl(io.StringIO("\n" * (MAX_LINES + 1)))
        self.assertEqual(parsed.line_count, MAX_LINES + 1)
        self.assertIn("line limit", parsed.errors[-1])

    def test_cli_exit_codes(self):
        for records, timeout, expected in [
            ([{"elapsed_ms": 0, "event": "pcm_state", "pcm_ctrl": "INIT"}, {"elapsed_ms": 60, "event": "pcm_state", "pcm_ctrl": "INIT"}], 50, 3),
            ([{"elapsed_ms": 0, "event": "source_error", "message": "source fail"}], 50, 4),
            ([{"elapsed_ms": 0, "event": "boot_ack", "ack": "yes"}], 50, 2),
        ]:
            stream = io.StringIO("".join(json.dumps(row) + "\n" for row in records))
            with patch("sys.stdin", stream), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(["-", "--timeout-ms", str(timeout)]), expected)


if __name__ == "__main__":
    unittest.main()
