"""Synthetic regular-file tests for the read-only GFH inventory scanner."""

from pathlib import Path
import struct
import tempfile
import unittest

from tools.mt6261.gfh_scan import scan


def file_info(file_length, load_address, jump_offset=0x38):
    header = bytearray(0x38)
    header[:4] = b"MMM\x01"
    struct.pack_into("<I", header, 4, 0x38)
    header[8:17] = b"FILE_INFO"
    struct.pack_into("<HBB", header, 0x18, 0, 0, 0)
    struct.pack_into("<7I", header, 0x1c, load_address, file_length,
                     file_length, 0x38, 0, jump_offset, 0)
    return bytes(header)


class GfhScanTests(unittest.TestCase):
    def test_reports_structural_headers_and_nested_offsets_only(self):
        data = bytearray(b"\xff" * 0x240)
        data[0x20:0x20 + 0x38] = file_info(0x180, 0x10002000)
        data[0x80:0x80 + 0x38] = file_info(0x70, 0x10003000)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "fixture.bin"
            path.write_bytes(data)
            result = scan(path)

        self.assertEqual(result["candidate_count"], 2)
        self.assertEqual([item["container_offset"] for item in result["candidates"]],
                         [0x20, 0x80])
        self.assertEqual(result["nested_ranges"],
                         [{"parent_offset": 0x20, "child_offset": 0x80}])
        self.assertNotIn("payload", result["candidates"][0])

    def test_finds_header_across_scan_chunk_boundary(self):
        offset = 64 * 1024 - 9
        data = bytearray(b"\x00" * (offset + 0x100))
        data[offset:offset + 0x38] = file_info(0x80, 0x10000000)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "fixture.bin"
            path.write_bytes(data)
            result = scan(path)
        self.assertEqual(result["candidate_count"], 1)
        self.assertEqual(result["candidates"][0]["container_offset"], offset)

    def test_keeps_nonboot_entry_metadata_as_candidate(self):
        data = bytearray(b"\xff" * 0x100)
        data[:0x38] = file_info(0x80, 0x10000000, jump_offset=0)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "fixture.bin"
            path.write_bytes(data)
            result = scan(path)
        self.assertEqual(result["candidate_count"], 1)
        self.assertFalse(result["candidates"][0]["entry_offset_valid"])
        self.assertIsNone(result["candidates"][0]["entry_address"])

    def test_rejects_nonregular_input_and_oversized_container(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "fixture.bin"
            path.write_bytes(b"x" * 32)
            with self.assertRaisesRegex(ValueError, "byte limit"):
                scan(path, max_bytes=16)
            link = Path(temp) / "link.bin"
            link.symlink_to(path)
            with self.assertRaises(OSError):
                scan(link)

    def test_candidate_limit_bounds_adversarial_inventory(self):
        data = bytearray(b"\xff" * (1025 * 0x80))
        for index in range(1025):
            offset = index * 0x80
            data[offset:offset + 0x38] = file_info(0x60, 0x10000000 + offset)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "fixture.bin"
            path.write_bytes(data)
            with self.assertRaisesRegex(ValueError, "candidate count"):
                scan(path)


if __name__ == "__main__":
    unittest.main()
