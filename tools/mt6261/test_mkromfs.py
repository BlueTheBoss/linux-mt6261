#!/usr/bin/env python3
"""Unit tests for deterministic pure-Python ROMFS v1 image builder."""

from pathlib import Path
import struct
import tempfile
import unittest

import mkromfs


def _sum_be32(data: bytes) -> int:
    total = 0
    for (word,) in struct.iter_unpack(">I", data):
        total = (total + word) & 0xFFFFFFFF
    return total


def _parse_romfs(img: bytes):
    assert img[:8] == b"-rom1fs-"
    total_size, _ = struct.unpack_from(">II", img, 8)
    assert _sum_be32(img[:min(total_size, 512)]) == 0
    vol_end = img.index(b"\x00", 16)
    volume = img[16:vol_end].decode("utf-8")
    first_off = mkromfs._align16(vol_end + 1)

    def read_dir(offset: int):
        out = {}
        cur = offset
        while cur:
            nextfh, spec, size, _ = struct.unpack_from(">IIII", img, cur)
            assert (cur & 15) == 0
            name_end = img.index(b"\x00", cur + 16)
            name = img[cur + 16:name_end].decode("utf-8")
            hdr_end = mkromfs._align16(name_end + 1)
            assert _sum_be32(img[cur:hdr_end]) == 0
            kind = nextfh & 7
            if name not in (".", ".."):
                if kind == mkromfs.ROMFH_DIR:
                    out[name] = ("dir", read_dir(spec))
                elif kind == mkromfs.ROMFH_REG:
                    out[name] = ("file", img[hdr_end:hdr_end + size], bool(nextfh & mkromfs.ROMFH_EXEC))
                elif kind == mkromfs.ROMFH_SYM:
                    out[name] = ("sym", img[hdr_end:hdr_end + size].decode("utf-8"))
            cur = nextfh & ~15
        return out

    return volume, total_size, read_dir(first_off)


class MkRomfsTest(unittest.TestCase):
    def test_deterministic_nested_tree_and_checksums(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "root"
            (src / "etc").mkdir(parents=True)
            (src / "bin").mkdir(parents=True)
            (src / "empty.txt").write_bytes(b"")
            (src / "etc" / "version").write_text("lavos-stage3a\n", encoding="utf-8")
            bin_data = bytes((i * 37 + 13) & 0xFF for i in range(5000))
            (src / "etc" / "blob.bin").write_bytes(bin_data)
            exe = src / "bin" / "hello"
            exe.write_bytes(b"bFLT-placeholder")
            exe.chmod(0o755)
            (src / "link").symlink_to("etc/version")

            tree = mkromfs.load_directory_tree(src)
            img1 = mkromfs.build_romfs_from_tree(tree, volume_name="lavos-test")
            img2 = mkromfs.build_romfs_from_tree(tree, volume_name="lavos-test")
            self.assertEqual(img1, img2)
            self.assertEqual(len(img1) % 1024, 0)

            volume, total_size, parsed = _parse_romfs(img1)
            self.assertEqual(volume, "lavos-test")
            self.assertLessEqual(total_size, len(img1))
            self.assertEqual(parsed["empty.txt"], ("file", b"", False))
            self.assertEqual(parsed["link"], ("sym", "etc/version"))
            self.assertEqual(parsed["bin"][1]["hello"], ("file", b"bFLT-placeholder", True))
            self.assertEqual(parsed["etc"][1]["version"], ("file", b"lavos-stage3a\n", False))
            self.assertEqual(parsed["etc"][1]["blob.bin"], ("file", bin_data, False))

    def test_invalid_volume_name_or_missing_dir(self):
        with self.assertRaises(ValueError):
            mkromfs.load_directory_tree(Path("/nonexistent/lavos/romfs/dir"))


if __name__ == "__main__":
    unittest.main()
