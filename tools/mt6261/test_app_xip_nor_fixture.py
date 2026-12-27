#!/usr/bin/env python3
"""Focused safety and reproducibility checks for the virtual NOR app fixture."""

from pathlib import Path
import struct
import tempfile
import unittest

import build_app_xip_nor_fixture as fixture


ROOT = Path(__file__).resolve().parents[2]


def make_xip_binary(flags=0):
    text = b"\x00\x00\xa0\xe1" * 2
    end = 64 + len(text)
    header = struct.pack(
        ">4s15I", b"bFLT", 4, 64, end, end, end,
        1024, end, 0, flags, 0, 0, 0, 0, 0, 0)
    return header + text


class AppXipNorFixtureTest(unittest.TestCase):
    def test_deterministic_layout_and_protected_window(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            app = out / "tiny-xip.bflt"
            app.write_bytes(make_xip_binary())
            first = fixture.build(app, out / "one.nor", out / "one.romfs",
                                  out / "one.json")
            second = fixture.build(app, out / "two.nor", out / "two.romfs",
                                   out / "two.json")
            self.assertEqual(first["nor"]["sha256"], second["nor"]["sha256"])
            self.assertEqual(first["romfs"]["sha256"], second["romfs"]["sha256"])
            self.assertEqual(first["nor"]["expected_entry_address"], 0x10191140)
            self.assertEqual(first["nor"]["window_start_offset"], 0x191000)
            self.assertEqual(first["nor"]["window_end_offset_exclusive"], 0x1FC000)
            self.assertFalse(first["nor"]["protected_region_overlap"])
            image = (out / "one.nor").read_bytes()
            self.assertEqual(image[:0x191000], b"\xff" * 0x191000)
            self.assertEqual(image[0x1FC000:], b"\xff" * (0x400000 - 0x1FC000))

    def test_rejects_ram_loaded_application(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            ram_app = out / "ram.bflt"
            ram_app.write_bytes(make_xip_binary(flags=1))
            with self.assertRaisesRegex(ValueError, "not an uncompressed XIP"):
                fixture.build(ram_app, out / "nor", out / "romfs", out / "manifest")

    def test_accepts_gotpic_application_only_at_fixed_text_base(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            app = out / "gotpic.bflt"
            app.write_bytes(make_xip_binary(flags=2))
            report = fixture.build(app, out / "nor", out / "romfs",
                                   out / "manifest")
            self.assertTrue(report["binary"]["gotpic"])
            self.assertEqual(report["nor"]["expected_text_start_address"], 0x10191140)
            self.assertEqual(report["binary"]["flags"], 2)


if __name__ == "__main__":
    unittest.main()
