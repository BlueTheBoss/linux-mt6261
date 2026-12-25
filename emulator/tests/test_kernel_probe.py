import struct
import unittest

from lavemu.kernel_probe import decode_initcall_trace


class InitcallTraceTests(unittest.TestCase):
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

    def test_ignores_uninitialized_reserved_trace(self):
        self.assertIsNone(decode_initcall_trace(bytes(16)))

    def test_rejects_wrong_size(self):
        with self.assertRaises(ValueError):
            decode_initcall_trace(bytes(12))


if __name__ == "__main__":
    unittest.main()
