import unittest

from dsp_init import classify, main
import contextlib
import io
from pathlib import Path
import tempfile
from dsp_load import required_segments


def snapshot():
    return {
        "selector": 24,
        "initialization": {"stage": "pcm_start", "result": 0},
        "load": {"result": 0, "segments": [list(k) for k in required_segments(24)]},
        "handshake": {"expected": [0x8888, 0x8888], "observed": [0x8888, 0x8888]},
        "selector_word": {"observed": 0x8000},
        "task_registration": {"expected": True, "observed": True},
        "event": {"expected_key": 5, "observed_key": 5,
                  "expected_callback": 0xF03037B1, "observed_callback": 0xF03037B1,
                  "delivered": True},
        "irq_ack_error": "", "timeout_reason": "none", "dsp_state": "running",
        "pcm_state": ["INIT", "READY", "START", "RUNNING"],
        "observation_log": ["snapshot is synthetic host fixture"],
    }


class DspInitTests(unittest.TestCase):
    def test_complete_explicit_success_path(self):
        self.assertEqual(classify(snapshot())["status"], "TRACE_CONSISTENT")

    def test_missing_load_segment_fails_and_is_named(self):
        value = snapshot()
        value["selector"] = 6001
        value["load"] = {"result": 0, "segments": [list(k) for k in required_segments(6001)[:-1]]}
        result = classify(value)
        self.assertEqual(result["load_validation"], "INVALID")
        self.assertEqual(result["missing_segments"], [list(required_segments(6001)[-1])])

    def test_nonzero_result_and_unknown_load_fail(self):
        value = snapshot()
        value["load"]["result"] = -1
        self.assertEqual(classify(value)["load_validation"], "INVALID")
        value = snapshot()
        value["load"] = {"result": None, "segments": None}
        self.assertEqual(classify(value)["load_validation"], "UNKNOWN")

    def test_handshake_task_event_and_irq_errors_fail(self):
        for path, replacement in (("handshake", {"expected": [0x8888, 0x8888], "observed": [0x8888, 0]}),
                                  ("task_registration", {"expected": True, "observed": False}),
                                  ("event", {"expected_key": 5, "observed_key": 4,
                                   "expected_callback": 0xF03037B1, "observed_callback": 0xF03037B1,
                                   "delivered": False})):
            value = snapshot()
            value[path] = replacement
            self.assertEqual(classify(value)["status"], "FAIL")
        value = snapshot()
        value["irq_ack_error"] = "ack timeout"
        self.assertTrue(any("IRQ acknowledgement" in r for r in classify(value)["reasons"]))

    def test_discarded_result_cannot_hide_which_poll_failed(self):
        for rc, observed, failed in ((-1, [None, None], 1), (-2, [0x8888, None], 2)):
            value = snapshot()
            value["initialization"]["result"] = 0  # legacy cached success
            value["load"]["result"] = rc
            value["handshake"]["observed"] = observed
            result = classify(value)
            self.assertEqual(result["status"], "FAIL")
            self.assertEqual(result["load_result"], rc)
            self.assertIn(f"handshake {failed} unknown", result["reasons"])

    def test_unknowns_and_timeout_fail_closed(self):
        for key in ("selector", "dsp_state", "pcm_state", "timeout_reason", "irq_ack_error"):
            value = snapshot()
            value[key] = None
            self.assertEqual(classify(value)["status"], "FAIL", key)
        value = snapshot()
        value["timeout_reason"] = "DSP handshake deadline"
        self.assertEqual(classify(value)["status"], "FAIL")

    def test_ready_is_not_synthesized_or_skipped(self):
        for states in (["INIT", "START", "RUNNING"], ["INIT", "READY", "RUNNING"],
                       ["INIT", "READY", "START"], ["READY", "START", "RUNNING"]):
            value = snapshot()
            value["pcm_state"] = states
            self.assertEqual(classify(value)["status"], "FAIL", states)

    def test_repeated_consecutive_state_is_allowed(self):
        value = snapshot()
        value["pcm_state"] = ["INIT", "READY", "READY", "START", "RUNNING"]
        self.assertEqual(classify(value)["status"], "TRACE_CONSISTENT")

    def test_legacy_word_and_missing_callback(self):
        value = snapshot()
        value["selector_word"]["observed"] = 0x8100
        self.assertIn("selector request word mismatch", classify(value)["reasons"])
        value = snapshot()
        value["event"]["observed_callback"] = 0xf0303838
        self.assertIn("callback mismatch", classify(value)["reasons"])
        value = snapshot()
        value["event"]["delivered"] = False
        self.assertIn("event not delivered", classify(value)["reasons"])

    def test_init_only_does_not_imply_dsp_running(self):
        value = snapshot()
        value["dsp_state"] = "stopped"
        self.assertEqual(classify(value)["status"], "FAIL")
        value["pcm_state"] = ["INIT"]
        value["timeout_reason"] = "waiting for READY"
        result = classify(value)
        self.assertEqual(result["pcm_state"], ["INIT"])
        self.assertFalse(result["hardware_success"])

    def test_cli_bounds_and_duplicate_keys(self):
        with tempfile.TemporaryDirectory() as temp, contextlib.redirect_stdout(io.StringIO()):
            path = Path(temp) / "snapshot.json"
            for raw in ('{"selector": 24, "selector": 0}', ' ' * 65537, '[' * 2000):
                path.write_text(raw)
                self.assertEqual(main([str(path)]), 2)
            self.assertEqual(main([str(Path(__file__).with_name("init-timeout.json"))]), 3)

    def test_strict_schema_rejects_extra_fields(self):
        value = snapshot()
        value["mmio"] = "not accepted"
        with self.assertRaises(ValueError):
            classify(value)


if __name__ == "__main__":
    unittest.main()
