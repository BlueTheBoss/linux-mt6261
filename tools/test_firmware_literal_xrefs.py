import struct
import unittest

from tools.firmware_literal_xrefs import scan_bytes


class FirmwareLiteralXrefTests(unittest.TestCase):
    def test_arm_literal_load_reports_pool_location_and_value(self):
        # ldr r0, [pc, #4]; two NOPs; .word 0xa0030000
        data = struct.pack("<4I", 0xE59F0004, 0xE1A00000,
                           0xE1A00000, 0xA0030000)
        result = scan_bytes(data, 0x1000, 0, 0x1000, 4, "arm",
                            0xA0000000, 0xA1000000)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["instruction_va"], 0x1000)
        self.assertEqual(result[0]["literal_va"], 0x100C)
        self.assertEqual(result[0]["literal_file_offset"], 12)
        self.assertEqual(result[0]["value"], 0xA0030000)

    def test_thumb_pc_alignment_resolves_literal(self):
        # Thumb LDR r0,[pc,#0] at VA 0x1002 reads aligned (PC+4)=0x1004.
        data = struct.pack("<HHI", 0x46C0, 0x4800, 0xA0910004)
        result = scan_bytes(data, 0x1000, 0, 0x1002, 2, "thumb",
                            0xA0000000, 0xA1000000)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["literal_va"], 0x1004)
        self.assertEqual(result[0]["value"], 0xA0910004)

    def test_out_of_range_constant_is_ignored(self):
        data = struct.pack("<4I", 0xE59F0004, 0xE1A00000,
                           0xE1A00000, 0x10001000)
        self.assertEqual(scan_bytes(data, 0x1000, 0, 0x1000, 4, "arm",
                                    0xA0000000, 0xA1000000), [])

    def test_unmapped_code_range_fails_closed(self):
        with self.assertRaises(ValueError):
            scan_bytes(bytes(8), 0x1000, 0, 0x2000, 4, "arm",
                        0xA0000000, 0xA1000000)


if __name__ == "__main__":
    unittest.main()
