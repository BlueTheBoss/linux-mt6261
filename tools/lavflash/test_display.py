"""Host tests for binary LCD frame validation and RGB565 conversion."""

from pathlib import Path
import struct
import tempfile
import unittest
import zlib

from lavflash.display import FRAME_BYTES, HEADER, convert_capture


class DisplayCaptureTests(unittest.TestCase):
    def frame(self, payload: bytes) -> bytes:
        return HEADER.pack(b"LAFR", 1, 128, 160, 1, 7, len(payload),
                           zlib.crc32(payload)) + payload

    def test_frame_converts_and_preserves_metadata(self):
        payload = bytes((0xf8, 0x00)) * (FRAME_BYTES // 2)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source, destination = root / "frame.lafr", root / "frame.ppm"
            source.write_bytes(self.frame(payload))
            result = convert_capture(source, destination)
            ppm = destination.read_bytes()
        self.assertEqual(result["sequence"], 7)
        self.assertEqual(ppm[:len(b"P6\n128 160\n255\n")], b"P6\n128 160\n255\n")
        self.assertEqual(ppm[len(b"P6\n128 160\n255\n"):][:3], bytes((255, 0, 0)))

    def test_crc_mismatch_is_rejected(self):
        payload = bytes(FRAME_BYTES)
        data = bytearray(self.frame(payload))
        data[-1] = 1
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "bad.lafr"
            source.write_bytes(data)
            with self.assertRaisesRegex(ValueError, "CRC32"):
                convert_capture(source, Path(temporary) / "bad.ppm")

    def test_wrong_dimensions_are_rejected(self):
        payload = bytes(FRAME_BYTES)
        data = HEADER.pack(b"LAFR", 1, 160, 128, 1, 0, len(payload),
                           zlib.crc32(payload)) + payload
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "wrong.lafr"
            source.write_bytes(data)
            with self.assertRaisesRegex(ValueError, "geometry"):
                convert_capture(source, Path(temporary) / "wrong.ppm")


if __name__ == "__main__":
    unittest.main()
