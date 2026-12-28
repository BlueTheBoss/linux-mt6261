#!/usr/bin/env python3
"""Unit tests for bFLT v4 executable auditor."""

from pathlib import Path
import struct
import tempfile
import unittest

import audit_bflt


def _make_bflt(code=b"\x00\x00\xa0\xe1" * 4, data=b"", bss=0, stack=4096,
               flags=audit_bflt.BFLT_FLAG_RAM, rev=4, magic=b"bFLT",
               reloc_count=0):
    hdr_sz = 64
    data_start = hdr_sz + len(code)
    data_end = data_start + len(data)
    bss_end = data_end + bss
    hdr = struct.pack(
        ">4s15I",
        magic, rev, hdr_sz, data_start, data_end, bss_end,
        stack, data_end, reloc_count, flags, 0, 0, 0, 0, 0, 0,
    )
    return hdr + code + data + b"\0" * (reloc_count * 4)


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

    def test_reports_nommu_full_copy_request_and_buddy_order(self):
        blob = _make_bflt(code=b"x" * 195248, data=b"x" * 216,
                          bss=36596, stack=16384, reloc_count=1113)
        info = audit_bflt.parse_bflt_header(blob)
        mapping = info["nommu_private_mapping"]
        self.assertEqual(mapping["mapping_type"], "full_ram_copy")
        self.assertEqual(mapping["requested_bytes_before_page_align"], 248512)
        self.assertEqual(mapping["page_aligned_mmap_bytes"], 249856)
        self.assertEqual(mapping["buddy_allocation_order"], 6)
        self.assertEqual(mapping["buddy_block_bytes"], 262144)
        self.assertEqual(mapping["request_scope"], "minimum_excludes_exec_argv_env_stack")

    def test_exec_argument_stack_overhead_can_cross_order_boundary(self):
        minimum = audit_bflt.nommu_private_mapping(
            195312, 216, 36596, 16384, 1113,
            audit_bflt.BFLT_FLAG_RAM)
        at_order_six_limit = audit_bflt.nommu_private_mapping(
            195312, 216, 36596, 16384, 1113,
            audit_bflt.BFLT_FLAG_RAM, exec_extra_stack_bytes=13632)
        beyond_order_six_limit = audit_bflt.nommu_private_mapping(
            195312, 216, 36596, 16384, 1113,
            audit_bflt.BFLT_FLAG_RAM, exec_extra_stack_bytes=13633)
        self.assertEqual(minimum["buddy_allocation_order"], 6)
        self.assertEqual(at_order_six_limit["buddy_allocation_order"], 6)
        self.assertEqual(beyond_order_six_limit["buddy_allocation_order"], 7)
        self.assertEqual(beyond_order_six_limit["exec_extra_stack_bytes"], 13633)
        self.assertEqual(beyond_order_six_limit["request_scope"],
                         "including_supplied_exec_extra_stack")

    def test_ram_mapping_crosses_to_order_seven_after_page_boundary(self):
        below = audit_bflt.nommu_private_mapping(
            262136, 0, 0, 0, 0, audit_bflt.BFLT_FLAG_RAM)
        above = audit_bflt.nommu_private_mapping(
            262141, 0, 0, 0, 0, audit_bflt.BFLT_FLAG_RAM)
        self.assertEqual(below["buddy_allocation_order"], 6)
        self.assertEqual(above["buddy_allocation_order"], 7)
        self.assertEqual(above["buddy_block_bytes"], 512 * 1024)

    def test_xip_text_is_excluded_from_private_ram_mapping(self):
        info = audit_bflt.parse_bflt_header(
            _make_bflt(code=b"x" * 1024, data=b"x" * 128,
                       bss=256, stack=512,
                       flags=audit_bflt.BFLT_FLAG_GOTPIC))
        mapping = info["nommu_private_mapping"]
        self.assertEqual(mapping["mapping_type"], "xip_text_plus_ram_data")
        self.assertEqual(mapping["text_mapping_bytes"], 0)
        self.assertEqual(mapping["buddy_allocation_order"], 0)

    def test_rejects_non_power_of_two_page_size(self):
        with self.assertRaises(ValueError):
            audit_bflt.nommu_private_mapping(
                64, 0, 0, 0, 0, audit_bflt.BFLT_FLAG_RAM, page_size=3000)

    def test_rejects_negative_exec_stack_extra(self):
        with self.assertRaises(ValueError):
            audit_bflt.nommu_private_mapping(
                64, 0, 0, 0, 0, audit_bflt.BFLT_FLAG_RAM,
                exec_extra_stack_bytes=-1)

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
