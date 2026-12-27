import unittest

from lavemu.bus import MmioFault, VirtualRtcRegisters


class VirtualRtcTests(unittest.TestCase):
    def test_fixed_calendar_fields_are_read_only_16_bit_values(self):
        rtc = VirtualRtcRegisters()
        expected = {
            0x14: 56, 0x18: 34, 0x1c: 12, 0x20: 29,
            0x24: 4, 0x28: 2, 0x2c: 24,
        }
        for offset, value in expected.items():
            self.assertEqual(rtc.read(rtc.base + offset, 2), value)
        self.assertEqual(len(rtc.events), 7)
        self.assertTrue(all(event["operation"] == "read" and
                            event["width"] == 2 for event in rtc.events))

    def test_unknown_fields_and_writes_fail_closed(self):
        rtc = VirtualRtcRegisters()
        with self.assertRaises(MmioFault):
            rtc.read(rtc.base + 0x10, 2)
        with self.assertRaises(MmioFault):
            rtc.read(rtc.base + 0x14, 4)
        with self.assertRaises(MmioFault):
            rtc.write(rtc.base + 0x14, 2, 57)

    def test_rtc_001_invalid_month_profile_advances_seconds_only(self):
        rtc = VirtualRtcRegisters("rtc-001-invalid-month")
        self.assertEqual(rtc.read(rtc.base + 0x14, 2), 22)
        self.assertEqual(rtc.read(rtc.base + 0x28, 2), 0)
        self.assertEqual(rtc.read(rtc.base + 0x24, 2), 7)
        rtc.advance_seconds(13)
        self.assertEqual(rtc.read(rtc.base + 0x14, 2), 35)
        self.assertEqual(rtc.read(rtc.base + 0x28, 2), 0)
        with self.assertRaises(ValueError):
            VirtualRtcRegisters("bogus")

    def test_synthetic_progressing_fixture_advances_between_stable_samples(self):
        rtc = VirtualRtcRegisters("synthetic-progressing")
        sec = rtc.base + 0x14
        self.assertEqual(rtc.read(sec, 2), 56)
        self.assertEqual(rtc.read(sec, 2), 56)
        self.assertEqual(rtc.read(sec, 2), 57)
        self.assertEqual(rtc.read(sec, 2), 57)


if __name__ == "__main__":
    unittest.main()
