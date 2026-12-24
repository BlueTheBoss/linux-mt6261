#!/usr/bin/env python3
"""Host tests for the read-only GFH structure auditor."""

import importlib.util
from pathlib import Path
import struct
import tempfile
import unittest

SPEC = importlib.util.spec_from_file_location(
    "gfh_audit", Path(__file__).with_name("gfh_audit.py"))
gfh_audit = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gfh_audit)


def make_image() -> bytes:
    header_len = 0x38
    jump = 0x40
    data = bytearray(0x48)
    data[:4] = b"MMM\x01"
    struct.pack_into("<I", data, 4, header_len)
    data[8:17] = b"FILE_INFO"
    struct.pack_into("<I", data, 0x14, 1)
    struct.pack_into("<H", data, 0x18, 1)
    data[0x1A] = 7
    data[0x1B] = 0
    struct.pack_into("<7I", data, 0x1C,
                     0x10000000, len(data), 0xFFFFFFFF,
                     header_len, 0, jump, 0)
    struct.pack_into("<I", data, jump, 0xEA000000)
    return bytes(data)


class GfhAuditTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "candidate.gfh"
        self.path.write_bytes(make_image())

    def tearDown(self):
        self.tmp.cleanup()

    def test_valid_structure_and_entry(self):
        result = gfh_audit.audit(self.path)
        self.assertTrue(result["structurally_valid"])
        self.assertTrue(result["entry_is_arm_branch"])
        self.assertEqual(result["entry_addr"], "0x10000040")

    def test_rejects_mismatched_declared_length(self):
        data = bytearray(self.path.read_bytes())
        struct.pack_into("<I", data, 0x20, len(data) + 1)
        self.path.write_bytes(data)
        with self.assertRaisesRegex(ValueError, "file_len"):
            gfh_audit.audit(self.path)

    def test_rejects_invalid_jump_range(self):
        data = bytearray(self.path.read_bytes())
        struct.pack_into("<I", data, 0x30, len(data))
        self.path.write_bytes(data)
        with self.assertRaisesRegex(ValueError, "jump offset"):
            gfh_audit.audit(self.path)

    def test_rejects_header_length_beyond_file(self):
        data = bytearray(self.path.read_bytes())
        struct.pack_into("<I", data, 4, len(data) + 1)
        self.path.write_bytes(data)
        with self.assertRaisesRegex(ValueError, "header length"):
            gfh_audit.audit(self.path)

    def test_rejects_payload_offset_inside_gfh_header(self):
        data = bytearray(self.path.read_bytes())
        struct.pack_into("<I", data, 0x28, 0x37)
        self.path.write_bytes(data)
        with self.assertRaisesRegex(ValueError, "payload offset"):
            gfh_audit.audit(self.path)

    def test_rejects_truncated_entry_word(self):
        data = bytearray(self.path.read_bytes())
        struct.pack_into("<I", data, 0x30, len(data) - 2)
        self.path.write_bytes(data)
        with self.assertRaisesRegex(ValueError, "jump offset"):
            gfh_audit.audit(self.path)

    def test_rejects_loaded_range_overflow(self):
        data = bytearray(self.path.read_bytes())
        struct.pack_into("<I", data, 0x1C, 0xffffffb9)
        self.path.write_bytes(data)
        with self.assertRaisesRegex(ValueError, "loaded image range"):
            gfh_audit.audit(self.path)


if __name__ == "__main__":
    unittest.main()
