import unittest

from dsp_selector import legacy_word, stock_word


# Captured from stock_audio.py --check-loader on the documented local image.
# Expected values contain register results only, no firmware payload data.
REGRESSION = {
    0: (0x8001, 0x8001),
    5: (0x8020, 0x8020),
    7: (0x8080, 0x8080),
    24: (0x8000, 0x8100),
    25: (0x8000, 0x8200),
    6001: (0x8000, 0x8002),
}


class SelectorWordTests(unittest.TestCase):
    def test_stock_and_legacy_regression_fixtures(self):
        for selector, (stock_expected, legacy_expected) in REGRESSION.items():
            with self.subTest(selector=selector):
                self.assertEqual(stock_word(selector), stock_expected)
                self.assertEqual(legacy_word(selector), legacy_expected)

    def test_stock_arm_register_shift_and_halfword_width(self):
        cases = {
            0: 0x8001,        # register shift zero leaves 1 unchanged
            14: 0xC000,       # bit 14 survives alongside busy
            15: 0x8000,       # selector bit collides with busy bit
            16: 0x8000,       # result bit is truncated by STRH
            31: 0x8000,       # 32-bit result, then halfword store
            32: 0x8000,       # ARM shift >= 32 yields zero
            255: 0x8000,      # low 8-bit shift amount remains 255
            256: 0x8001,      # low 8 shift bits are zero
            257: 0x8002,
            0x10000: 0x8001,
            0xFFFFFFFF: 0x8000,
        }
        for selector, expected in cases.items():
            with self.subTest(selector=hex(selector)):
                self.assertEqual(stock_word(selector), expected)

    def test_legacy_uses_only_low_nibble_after_u16_narrowing(self):
        self.assertEqual(legacy_word(0x0008), 0x8100)
        self.assertEqual(legacy_word(0x0018), 0x8100)
        self.assertEqual(legacy_word(0x10008), 0x8100)
        self.assertEqual(legacy_word(0xFFFF), 0x8000)
        self.assertEqual(legacy_word(0xFFFFFFFF), 0x8000)

    def test_selector_type_and_range_rejected(self):
        for value in (-1, 0x100000000, True, False, 1.0, "5", None):
            with self.subTest(value=repr(value)):
                with self.assertRaises(ValueError):
                    stock_word(value)
                with self.assertRaises(ValueError):
                    legacy_word(value)


if __name__ == "__main__":
    unittest.main()
