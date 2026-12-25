import tempfile
import unittest
from unittest import mock
from pathlib import Path

from lavemu.nor import NorError, VirtualNorImage


class VirtualNorImageTests(unittest.TestCase):
    def make_image(self, directory):
        path = Path(directory) / "nor.img"
        path.write_bytes(bytes([0xff]) * 4096 + bytes([0xa5]) * 4096)
        return path

    def test_copy_on_write_program_erase_and_discard(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self.make_image(directory)
            with VirtualNorImage(path, 8192, 4096, 256) as nor:
                self.assertEqual(nor.read(4092, 8), bytes([0xff]) * 4 + bytes([0xa5]) * 4)
                nor.program(3, b"\xf0\x0f\x00")
                self.assertEqual(nor.read(3, 3), b"\xf0\x0f\x00")
                self.assertEqual(nor.overlay_blocks, 1)
                nor.erase(4096, 4096)
                self.assertEqual(nor.read(4096, 4), b"\xff" * 4)
                self.assertEqual(nor.overlay_blocks, 2)
                nor.discard()
                self.assertEqual(nor.overlay_blocks, 0)
                self.assertEqual(nor.read(3, 3), b"\xff" * 3)
                self.assertEqual(nor.read(4096, 4), b"\xa5" * 4)
            self.assertEqual(path.read_bytes()[3:6], b"\xff" * 3)
            self.assertEqual(path.read_bytes()[4096:4100], b"\xa5" * 4)

    def test_nor_rejects_zero_to_one_programming_and_cross_page_write(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self.make_image(directory)
            with VirtualNorImage(path, 8192, 4096, 256) as nor:
                nor.program(0, b"\x00")
                with self.assertRaisesRegex(NorError, "zero bits back to one"):
                    nor.program(0, b"\xff")
                with self.assertRaisesRegex(NorError, "page boundary"):
                    nor.program(255, b"\x00\x00")

    def test_geometry_alignment_and_bounds_are_strict(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self.make_image(directory)
            with self.assertRaisesRegex(NorError, "geometry"):
                VirtualNorImage(path, 8192, 3000, 256)
            with VirtualNorImage(path, 8192, 4096, 256) as nor:
                with self.assertRaisesRegex(NorError, "align"):
                    nor.erase(1, 4096)
                with self.assertRaisesRegex(NorError, "outside"):
                    nor.read(8192, 1)
                with self.assertRaisesRegex(NorError, "outside"):
                    nor.program(8192, b"x")

    def test_base_must_be_exact_sized_regular_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "short.img"
            path.write_bytes(bytes(10))
            with self.assertRaisesRegex(NorError, "exact declared size"):
                VirtualNorImage(path, 8192, 4096, 256)

    def test_persistent_overlay_reopens_and_discard_resets_it(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self.make_image(directory)
            overlay = Path(directory) / "nor.overlay"
            with VirtualNorImage(path, 8192, 4096, 256, overlay) as nor:
                nor.program(19, b"\xf0\x0f")
                nor.erase(4096, 4096)
            with VirtualNorImage(path, 8192, 4096, 256, overlay) as nor:
                self.assertEqual(nor.read(19, 2), b"\xf0\x0f")
                self.assertEqual(nor.read(4096, 2), b"\xff\xff")
                nor.discard()
            with VirtualNorImage(path, 8192, 4096, 256, overlay) as nor:
                self.assertEqual(nor.read(19, 2), b"\xff\xff")
                self.assertEqual(nor.read(4096, 2), b"\xa5\xa5")

    def test_persistent_overlay_has_single_writer_lock(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self.make_image(directory)
            overlay = Path(directory) / "nor.overlay"
            with VirtualNorImage(path, 8192, 4096, 256, overlay):
                with self.assertRaisesRegex(NorError, "already open"):
                    VirtualNorImage(path, 8192, 4096, 256, overlay)

    def test_failed_overlay_open_closes_base_descriptor(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self.make_image(directory)
            missing_overlay = Path(directory) / "missing" / "nor.overlay"
            with self.assertRaises(NorError):
                VirtualNorImage(path, 8192, 4096, 256, missing_overlay)

    def test_persistent_overlay_rejects_wrong_base_and_corruption(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self.make_image(directory)
            other = Path(directory) / "other.img"
            other.write_bytes(bytes([0]) * 8192)
            overlay = Path(directory) / "nor.overlay"
            with VirtualNorImage(path, 8192, 4096, 256, overlay) as nor:
                nor.program(1, b"\x7f")
            with self.assertRaisesRegex(NorError, "identity or geometry"):
                VirtualNorImage(other, 8192, 4096, 256, overlay)
            with overlay.open("r+b") as stream:
                stream.seek(-1, 2)
                stream.write(b"\x00")
            with self.assertRaisesRegex(NorError, "record is invalid"):
                VirtualNorImage(path, 8192, 4096, 256, overlay)

    def test_persistent_overlay_recovers_only_an_incomplete_final_record(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self.make_image(directory)
            overlay = Path(directory) / "nor.overlay"
            with VirtualNorImage(path, 8192, 4096, 256, overlay) as nor:
                nor.program(19, b"\xf0\x0f")
            valid_size = overlay.stat().st_size
            with overlay.open("ab") as stream:
                stream.write(b"\x00\x01torn")
            with VirtualNorImage(path, 8192, 4096, 256, overlay) as nor:
                self.assertTrue(nor.recovered_truncated_tail)
                self.assertEqual(nor.overlay_blocks, 1)
                self.assertEqual(nor.read(19, 2), b"\xf0\x0f")
            self.assertEqual(overlay.stat().st_size, valid_size)

    def test_complete_corrupt_overlay_record_is_still_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self.make_image(directory)
            overlay = Path(directory) / "nor.overlay"
            with VirtualNorImage(path, 8192, 4096, 256, overlay) as nor:
                nor.program(19, b"\xf0\x0f")
            with overlay.open("r+b") as stream:
                stream.seek(-1, 2)
                stream.write(b"\x00")
            with self.assertRaisesRegex(NorError, "record is invalid"):
                VirtualNorImage(path, 8192, 4096, 256, overlay)

    def test_caught_partial_append_is_rolled_back_before_next_record(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self.make_image(directory)
            overlay = Path(directory) / "nor.overlay"
            with VirtualNorImage(path, 8192, 4096, 256, overlay) as nor:
                valid_size = overlay.stat().st_size
                original_write_all = nor._write_all

                def partial_then_fail(fd, data):
                    original_write_all(fd, data[:7])
                    raise NorError("injected partial write")

                with mock.patch.object(nor, "_write_all", side_effect=partial_then_fail):
                    with self.assertRaisesRegex(NorError, "commit failed"):
                        nor.program(19, b"\xf0")
                self.assertEqual(overlay.stat().st_size, valid_size)
                nor.program(20, b"\x0f")
                self.assertEqual(nor.read(20, 1), b"\x0f")
            with VirtualNorImage(path, 8192, 4096, 256, overlay) as nor:
                self.assertEqual(nor.read(19, 1), b"\xff")
                self.assertEqual(nor.read(20, 1), b"\x0f")

    def test_failed_partial_append_rollback_poisoned_until_reopen(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self.make_image(directory)
            overlay = Path(directory) / "nor.overlay"
            with VirtualNorImage(path, 8192, 4096, 256, overlay) as nor:
                original_write_all = nor._write_all

                def partial_then_fail(fd, data):
                    original_write_all(fd, data[:7])
                    raise NorError("injected partial write")

                with mock.patch.object(nor, "_write_all", side_effect=partial_then_fail):
                    with mock.patch("lavemu.nor.os.ftruncate", side_effect=OSError("injected truncate failure")):
                        with self.assertRaisesRegex(NorError, "commit failed"):
                            nor.program(19, b"\xf0")
                with self.assertRaisesRegex(NorError, "unusable after failed append rollback"):
                    nor.program(20, b"\x0f")

    def test_append_position_failure_does_not_change_overlay(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self.make_image(directory)
            overlay = Path(directory) / "nor.overlay"
            with VirtualNorImage(path, 8192, 4096, 256, overlay) as nor:
                initial_size = overlay.stat().st_size
                with mock.patch("lavemu.nor.os.lseek", side_effect=OSError("injected seek failure")):
                    with self.assertRaisesRegex(NorError, "cannot position"):
                        nor.program(20, b"\x0f")
                self.assertEqual(overlay.stat().st_size, initial_size)
                self.assertEqual(nor.overlay_blocks, 0)


if __name__ == "__main__":
    unittest.main()
