#!/usr/bin/env python3
"""Host tests for the saved USB serial trace auditor."""

import importlib.util
from pathlib import Path
import tempfile
import unittest

SPEC = importlib.util.spec_from_file_location(
    "usb_trace_audit", Path(__file__).with_name("usb_trace_audit.py"))
trace_audit = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(trace_audit)


def line(number, payload):
    return f"USB IN #{number}: {len(payload)} byte(s): " + " ".join(
        f"{byte:02x}" for byte in payload)


class UsbTraceAuditTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "trace.txt"

    def tearDown(self):
        self.tmp.cleanup()

    def test_exact_probe_across_echo_and_packet_boundaries(self):
        data = b"lavos> txprobe\r\n" + trace_audit.EXPECTED + b"lavos> "
        self.path.write_text("\n".join(line(i + 1, data[i:i + 64])
                                         for i in range(0, len(data), 64)),
                             encoding="utf-8")
        result = trace_audit.audit(self.path)
        self.assertEqual(result["responses_found"], 1)
        self.assertEqual(result["exact_responses"], 1)
        self.assertEqual(result["responses"][0]["received_bytes"], 112)

    def test_duplicate_full_packet_is_reported_as_mismatch(self):
        data = (b"lavos> txprobe\r\n" + b"A" * 64 + b"A" * 64 +
                b"A" * 64 + b"B" * 48 + b"lavos> ")
        self.path.write_text("\n".join(line(i + 1, data[i:i + 64])
                                         for i in range(0, len(data), 64)),
                             encoding="utf-8")
        response = trace_audit.audit(self.path)["responses"][0]
        self.assertFalse(response["exact"])
        self.assertEqual(response["received_bytes"], 240)
        self.assertGreaterEqual(len(response["transfer_lengths"]), 4)

    def test_incomplete_response_is_not_passed(self):
        self.path.write_text(line(1, b"lavos> txprobe\r\n" + b"A" * 64), encoding="utf-8")
        result = trace_audit.audit(self.path)
        self.assertFalse(result["responses"][0]["complete"])
        self.assertEqual(result["exact_responses"], 0)

    def test_normalizes_terminal_backspace_editing(self):
        data = (b"lavos> txbr\x08 \x08\x08 \x08probe\r\n" +
                trace_audit.EXPECTED + b"lavos> ")
        self.path.write_text(line(1, data), encoding="utf-8")
        result = trace_audit.audit(self.path)
        self.assertEqual(result["responses_found"], 1)
        self.assertEqual(result["exact_responses"], 1)

    def test_declared_transfer_length_must_match_hex(self):
        self.path.write_text("USB IN #1: 2 byte(s): 41\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "declared 2 bytes"):
            trace_audit.audit(self.path)


if __name__ == "__main__":
    unittest.main()
