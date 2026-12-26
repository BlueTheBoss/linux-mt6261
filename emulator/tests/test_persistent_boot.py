"""Tests for Gate G modeled virtual persistent cold boot over disposable NOR."""

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from lavemu.nor import VirtualNorImage
from lavemu.persistent_boot import (
    NOR_CAPACITY,
    NOR_ERASE_SIZE,
    NOR_PAGE_SIZE,
    PRIMARY_SLOT_MAX,
    PRIMARY_SLOT_OFFSET,
    PersistentBootError,
    RECOVERY_SLOT_MAX,
    RECOVERY_SLOT_OFFSET,
    build_persistent_image,
    install_to_virtual_nor,
    parse_and_validate_gfh,
    run_virtual_cold_boot,
)


class PersistentBootContainerTests(unittest.TestCase):
    def _fake_package(self, payload: bytes = b"abcd" * 8) -> bytes:
        import struct, zlib
        crc = zlib.crc32(payload) & 0xFFFFFFFF
        return struct.pack("<4I", 0x4C415649, len(payload), 0x00008000 + len(payload), crc) + payload

    def test_valid_container_roundtrip_and_corruption_rejection(self):
        stage = b"\x00\x00\xa0\xe1" * 4
        pkg = self._fake_package()
        container = build_persistent_image(stage, pkg)
        with tempfile.TemporaryDirectory() as td:
            base = Path(td) / "base.nor"
            ovl = Path(td) / "ovl.json"
            base.write_bytes(b"\xff" * NOR_CAPACITY)
            install_to_virtual_nor(base, ovl, PRIMARY_SLOT_OFFSET, container)
            with VirtualNorImage(base, NOR_CAPACITY, NOR_ERASE_SIZE, NOR_PAGE_SIZE, overlay_path=ovl) as nor:
                s, p, meta = parse_and_validate_gfh(nor, PRIMARY_SLOT_OFFSET, PRIMARY_SLOT_MAX)
                self.assertEqual(s, stage)
                self.assertEqual(p, pkg)
                self.assertEqual(meta["slot_offset"], PRIMARY_SLOT_OFFSET)
            # Corrupt one payload byte -> CRC32 mismatch
            bad = bytearray(container)
            bad[-1] ^= 0x01
            install_to_virtual_nor(base, ovl, PRIMARY_SLOT_OFFSET, bytes(bad))
            with VirtualNorImage(base, NOR_CAPACITY, NOR_ERASE_SIZE, NOR_PAGE_SIZE, overlay_path=ovl) as nor:
                with self.assertRaises(PersistentBootError):
                    parse_and_validate_gfh(nor, PRIMARY_SLOT_OFFSET, PRIMARY_SLOT_MAX)
            # Truncated/interrupted install -> CRC32 mismatch
            install_to_virtual_nor(base, ovl, PRIMARY_SLOT_OFFSET, container, truncate_bytes=48)
            with VirtualNorImage(base, NOR_CAPACITY, NOR_ERASE_SIZE, NOR_PAGE_SIZE, overlay_path=ovl) as nor:
                with self.assertRaises(PersistentBootError):
                    parse_and_validate_gfh(nor, PRIMARY_SLOT_OFFSET, PRIMARY_SLOT_MAX)

    def test_both_slots_invalid_enters_bootrom_usb_recovery(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td) / "base.nor"
            ovl = Path(td) / "ovl.json"
            base.write_bytes(b"\xff" * NOR_CAPACITY)
            res = run_virtual_cold_boot(base, ovl)
            self.assertIsNone(res["selected_slot"])
            self.assertTrue(res["bootrom_usb_recovery_entered"])
            self.assertFalse(res["start_kernel_checkpoint_reached"])

    def test_rejects_oversized_or_unaligned_container(self):
        stage = b"\x00" * 16
        pkg = self._fake_package()
        with self.assertRaises(PersistentBootError):
            build_persistent_image(stage, pkg, load_addr=0x00200001)
        with self.assertRaises(PersistentBootError):
            build_persistent_image(stage, pkg, slot_max=32)


if __name__ == "__main__":
    unittest.main()
