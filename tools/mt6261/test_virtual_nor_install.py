#!/usr/bin/env python3
"""Synthetic-file tests for the virtual NOR installation planner."""

import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

SPEC = importlib.util.spec_from_file_location(
    "virtual_nor_install", Path(__file__).with_name("virtual_nor_install.py"))
installer = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(installer)
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "emulator"))
from lavemu.nor import NorError, VirtualNorImage  # noqa: E402


class VirtualNorInstallTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.manifest = self.root / "layout.json"
        self.base = self.root / "base.img"
        self.overlay = self.root / "overlay.cow"
        self.payload = self.root / "candidate.bin"
        self.payload.write_bytes(bytes(range(251)) * 3)
        self.base.write_bytes(b"\xff" * 8192)
        self.manifest.write_text(json.dumps({
            "format": "lavos-nor-layout-v1",
            "device": {"capacity_bytes": 8192, "evidence_state": "reported",
                       "evidence": "synthetic fixture only"},
            "regions": [{"name": "candidate-slot", "offset": 0,
                         "length": 8192, "evidence_state": "reported",
                         "evidence": "synthetic fixture only"}],
            "placements": [{"name": "test-image", "path": "candidate.bin",
                            "region": "candidate-slot", "offset": 256}],
        }), encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def test_plan_is_default_and_does_not_create_overlay(self):
        result = installer.run(self.manifest, self.base, self.overlay,
                               4096, 256, False, "test-image")
        self.assertEqual(result["mode"], "plan-only")
        self.assertFalse(result["installation_ready"])
        self.assertFalse(self.overlay.exists())
        self.assertEqual(self.base.read_bytes(), b"\xff" * 8192)

    def test_virtual_apply_verifies_persisted_overlay_and_base_immutability(self):
        result = installer.run(self.manifest, self.base, self.overlay,
                               4096, 256, True, "test-image")
        self.assertTrue(result["virtual_install_applied"])
        self.assertFalse(result["device_access"])
        self.assertEqual(self.base.read_bytes(), b"\xff" * 8192)
        from lavemu.nor import VirtualNorImage
        with VirtualNorImage(self.base, 8192, 4096, 256, self.overlay) as nor:
            self.assertEqual(nor.read(256, self.payload.stat().st_size),
                             self.payload.read_bytes())

    def test_non_erased_destination_and_nonempty_overlay_are_rejected(self):
        data = bytearray(self.base.read_bytes())
        data[256] = 0
        self.base.write_bytes(data)
        with self.assertRaisesRegex(ValueError, "not erased"):
            installer.run(self.manifest, self.base, self.overlay,
                           4096, 256, True, "test-image")
        self.base.write_bytes(b"\xff" * 8192)
        self.overlay.write_bytes(b"not a valid empty overlay")
        with self.assertRaisesRegex(ValueError, "truncated"):
            installer.run(self.manifest, self.base, self.overlay,
                           4096, 256, True, "test-image")

    def test_existing_valid_overlay_is_preserved_when_install_is_refused(self):
        with VirtualNorImage(self.base, 8192, 4096, 256, self.overlay) as nor:
            nor.program(0, b"\x7f")
        before = self.overlay.read_bytes()
        with self.assertRaisesRegex(ValueError, "requires an empty overlay"):
            installer.run(self.manifest, self.base, self.overlay,
                          4096, 256, True, "test-image")
        self.assertEqual(self.overlay.read_bytes(), before)
        with VirtualNorImage(self.base, 8192, 4096, 256, self.overlay) as nor:
            self.assertEqual(nor.read(0, 1), b"\x7f")

    def test_symlink_base_is_rejected_without_reading_target(self):
        link = self.root / "base-link"
        link.symlink_to(self.base)
        with self.assertRaisesRegex(ValueError, "regular file"):
            installer.run(self.manifest, link, self.overlay,
                           4096, 256, False, "test-image")

    def test_interrupted_virtual_install_discards_partial_overlay(self):
        original_program = VirtualNorImage.program
        calls = 0

        def fail_after_first_page(nor, offset, payload):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise NorError("injected virtual installer interruption")
            return original_program(nor, offset, payload)

        with mock.patch.object(VirtualNorImage, "program", fail_after_first_page):
            with self.assertRaisesRegex(NorError, "interruption"):
                installer.run(self.manifest, self.base, self.overlay,
                              4096, 256, True, "test-image")
        self.assertEqual(calls, 2)
        self.assertEqual(self.base.read_bytes(), b"\xff" * 8192)
        with VirtualNorImage(self.base, 8192, 4096, 256, self.overlay) as nor:
            self.assertEqual(nor.overlay_blocks, 0)
            self.assertEqual(nor.read(256, self.payload.stat().st_size),
                             b"\xff" * self.payload.stat().st_size)

    def test_manifest_digest_is_checked_against_the_exact_payload_bytes(self):
        placement = {"name": "test-image", "path": self.payload.name,
                     "region": "candidate-slot", "offset": 256}
        changed = bytearray(self.payload.read_bytes())
        changed[0] ^= 0xff
        with mock.patch.object(installer, "_read_placement",
                               return_value=(placement, bytes(changed))):
            with self.assertRaisesRegex(ValueError, "changed between audit"):
                installer.run(self.manifest, self.base, self.overlay,
                              4096, 256, True, "test-image")
        self.assertFalse(self.overlay.exists())
        self.assertEqual(self.base.read_bytes(), b"\xff" * 8192)


if __name__ == "__main__":
    unittest.main()
