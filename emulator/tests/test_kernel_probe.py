import struct
import unittest

from lavemu.kernel_probe import (INITCALL_TRACE_EVENTS, INITCALL_TRACE_BYTES,
                                 TRACE_STAGE_NAMES, decode_initcall_trace)


class InitcallTraceTests(unittest.TestCase):
    def test_names_normal_idle_entry_checkpoint(self):
        self.assertEqual(TRACE_STAGE_NAMES[15], "normal idle entry")

    def test_decodes_active_initcall(self):
        raw = struct.pack("<4I", 0x4c494354, 17, 0x0004f9fc, 0xffffffff)
        trace = decode_initcall_trace(raw)
        self.assertEqual(trace["sequence"], 17)
        self.assertEqual(trace["function_address"], "0x0004f9fc")
        self.assertFalse(trace["completed"])
        self.assertIsNone(trace["result"])

    def test_decodes_completed_initcall_result(self):
        raw = struct.pack("<4I", 0x4c494354, 18, 0x0004f9fc, 0xffffffda)
        trace = decode_initcall_trace(raw)
        self.assertTrue(trace["completed"])
        self.assertEqual(trace["result"], 0xffffffda)

    def test_decodes_bounded_entry_and_return_history(self):
        raw = bytearray(INITCALL_TRACE_BYTES)
        struct.pack_into("<8I", raw, 0, 0x4c494354, 74, 0x0004f9fc, 0,
                         3, 2, INITCALL_TRACE_EVENTS, 1)
        struct.pack_into("<5I", raw, 32, 0, 74, 0x0004f9fc, 0, 0)
        struct.pack_into("<5I", raw, 52, 1, 74, 0x0004f9fc, 0, 1)
        struct.pack_into("<5I", raw, 72, 2, 75, 0x0005a000, 0, 0)
        trace = decode_initcall_trace(raw)
        self.assertEqual(trace["event_count"], 3)
        self.assertTrue(trace["completed"])
        self.assertEqual([event["returned"] for event in trace["events"]],
                         [False, True, False])
        self.assertEqual(trace["events"][0]["sequence"], 74)
        self.assertEqual(trace["events"][1]["result"], 0)

    def test_ignores_uninitialized_reserved_trace(self):
        self.assertIsNone(decode_initcall_trace(bytes(16)))

    def test_rejects_wrong_size(self):
        with self.assertRaises(ValueError):
            decode_initcall_trace(bytes(12))


if __name__ == "__main__":
    unittest.main()
