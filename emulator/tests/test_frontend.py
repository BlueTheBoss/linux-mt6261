import unittest

try:
    from lavemu.frontend import VIRTUAL_KEYS, rgb565_be_to_qimage
    HAS_PYSIDE6 = True
except ImportError:
    HAS_PYSIDE6 = False


@unittest.skipUnless(HAS_PYSIDE6, "PySide6 optional frontend dependency not installed")
class FrontendTests(unittest.TestCase):
    def test_virtual_keypad_has_20_unique_verified_keys(self):
        self.assertEqual(len(VIRTUAL_KEYS), 20)
        coords = {(word, bit) for _label, word, bit, _code in VIRTUAL_KEYS}
        codes = {code for _label, _word, _bit, code in VIRTUAL_KEYS}
        self.assertEqual(len(coords), 20)
        self.assertEqual(len(codes), 20)

    def test_rgb565_be_to_qimage_preserves_primary_colors(self):
        # 2x2 big-endian RGB565: red, green, blue, white
        fb = bytes.fromhex("f800 07e0 001f ffff")
        image = rgb565_be_to_qimage(fb, width=2, height=2)
        self.assertEqual(image.width(), 2)
        self.assertEqual(image.height(), 2)
        self.assertEqual(image.pixelColor(0, 0).getRgb()[:3], (255, 0, 0))
        self.assertEqual(image.pixelColor(1, 0).getRgb()[:3], (0, 255, 0))
        self.assertEqual(image.pixelColor(0, 1).getRgb()[:3], (0, 0, 255))
        self.assertEqual(image.pixelColor(1, 1).getRgb()[:3], (255, 255, 255))

    def test_rgb565_be_to_qimage_rejects_wrong_size(self):
        with self.assertRaises(ValueError):
            rgb565_be_to_qimage(b"\x00\x00", width=2, height=2)

    def test_host_key_map_covers_verified_keypad_subset(self):
        from lavemu.frontend import HOST_KEY_MAP
        coords = set(HOST_KEY_MAP.values())
        self.assertGreaterEqual(len(coords), 19)
        for label, word, bit, _code in VIRTUAL_KEYS:
            if label != "CALL":
                self.assertIn((word, bit), coords, "missing host binding for %s" % label)


if __name__ == "__main__":
    unittest.main()
