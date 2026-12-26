#!/usr/bin/env python3
"""Unit tests for bFLT v4 executable auditor."""

from pathlib import Path
import struct
import tempfile
import unittest

import audit_bflt


def _make_bflt(code=b"\x00\x00\xa0\xe1" * 4, data=b"", bss=0, stack=4096,
               flags=audit_bflt.BFLT_FLAG_RAM, rev=4, magic=b"bFLT"):
    hdr_sz = 64
    data_start = hdr_sz + len(code)
    data_end = data_start + len(data)
    bss_end = data_end + bss
    hdr = struct.pack(
        ">4s15I",
        magic, rev, hdr_sz, data_start, data_end, bss_end,
        stack, data_end, 0, flags, 0, 0, 0, 0, 0, 0,
    )
    return hdr + code + data


class AuditBfltTest(unittest.TestCase):
    def test_valid_pic_bflt(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "init"
            p.write_bytes(_make_bflt(stack=4096, bss=128))
            report = audit_bflt.audit_bflt(p)
            self.assertTrue(report["passed"])
            self.assertEqual(report["text_size"], 16)
            self.assertEqual(report["bss_size"], 128)
            self.assertEqual(report["flags_decoded"], ["RAM"])

    def test_rejects_bad_magic_and_low_stack(self):
        with self.assertRaises(ValueError):
            audit_bflt.parse_bflt_header(_make_bflt(magic=b"\x7fELF"))
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "tiny"
            p.write_bytes(_make_bflt(stack=512))
            report = audit_bflt.audit_bflt(p, min_stack_bytes=2048)
            self.assertFalse(report["passed"])
            self.assertIn("stack_size", report["issues"][0])


if __name__ == "__main__":
    unittest.main()
