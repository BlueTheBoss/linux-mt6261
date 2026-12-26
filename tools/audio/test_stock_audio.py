import importlib.util
import struct
import unittest
from pathlib import Path

MODULE = Path(__file__).with_name("stock_audio.py")
spec = importlib.util.spec_from_file_location("stock_audio", MODULE)
stock_audio = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stock_audio)


class AnalyzerTests(unittest.TestCase):
    def test_thumb_call_and_pc_relative_literal_metadata(self):
        # At VA 0x10000100: BL to 0x10000110, then LDR r0,[pc,#0] at 0x104;
        # aligned literal slot 0x108 contains a target address.
        image = bytearray(0x140)
        image[0x100:0x104] = bytes.fromhex("00f006f8")
        image[0x104:0x106] = bytes.fromhex("0048")
        struct.pack_into("<I", image, 0x108, 0x82200000)
        refs = stock_audio.scan_thumb(bytes(image), 0x10000000, 0x10000100, 0x10)
        self.assertIn(("CALL", 0x10000100, 0x10000110), refs)
        self.assertIn(("LITERAL", 0x10000104, 0x82200000), refs)

    def test_candidate_metadata_hash(self):
        image = bytearray(64)
        image[4:7] = b"abc"
        struct.pack_into("<6I", image, 32, 7, 0, 1028, 0x1020, 0x1004, 3)
        row = stock_audio.descriptor(image, 0x1000, 0x102c, False)
        self.assertEqual(row[:4], (4, 3, 1028, 7))
        with self.assertRaises(ValueError):
            stock_audio.descriptor(image, 0x1000, 0x1028, False)
        self.assertEqual(row[-1],
                         "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")

    def test_conditional_branch_is_not_a_call(self):
        self.assertEqual(stock_audio.scan_thumb(bytes.fromhex("00db"), 0, 0, 2), [])

    def test_reject_entry_outside_image(self):
        with self.assertRaises(ValueError):
            stock_audio.scan_thumb(b"\0" * 8, 0x10000000, 0x10000020, 8)


if __name__ == "__main__":
    unittest.main()
