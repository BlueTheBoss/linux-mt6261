"""Host tests for LavFlash artifact and USB-state discovery."""

from pathlib import Path
import json
import struct
import tempfile
import unittest
import zlib

from lavflash.core import inspect_image, resolve_default_persistent_gfh, state_for_devices, usb_devices


class LavFlashCoreTests(unittest.TestCase):
    def fixture(self, root: Path) -> Path:
        import hashlib
        build = root / "sample"
        (build / "arch/arm/boot").mkdir(parents=True)
        (build / "handoff/diagnostic").mkdir(parents=True)
        image = b"ARM kernel fixture"
        stage = b"SYSRAM stage fixture"
        image_path = build / "arch/arm/boot/Image"
        image_path.write_bytes(image)
        (build / ".config").write_text(
            "CONFIG_ARCH_MT6261=y\nCONFIG_CPU_ARM7EJS=y\n"
            "# CONFIG_MMU is not set\nCONFIG_USB_G_SERIAL=y\n")
        package = struct.pack("<4I", 0x4C415649, len(image), 0x9000,
                              zlib.crc32(image)) + image
        (build / "handoff/staged-image.bin").write_bytes(package)
        digest = hashlib.sha256(stage).hexdigest()
        (build / "handoff/stage.bin").write_bytes(stage)
        (build / "handoff/diagnostic/stage-0.bin").write_bytes(stage)
        (build / "handoff/diagnostic/manifest.json").write_text(json.dumps({
            "0": {"file": "stage-0.bin", "size": len(stage), "sha256": digest}}))
        ih = hashlib.sha256(image).hexdigest()
        ph = hashlib.sha256(package).hexdigest()
        (build / "handoff/sizes.txt").write_text(
            "Kernel entry: 0x00008000\nKernel resident end: 0x00009000\n"
            f"Image: {len(image)} bytes, SHA-256 {ih}\n"
            f"staged-image.bin: {len(package)} bytes, SHA-256 {ph}\n"
            f"stage.bin: {len(stage)} bytes, SHA-256 {digest}\n")
        return build

    def test_valid_image_requires_audit_and_matching_package(self):
        with tempfile.TemporaryDirectory() as temp:
            record = inspect_image(self.fixture(Path(temp)))
        self.assertTrue(record.valid)
        self.assertEqual(record.features, ("USB gadget serial",))

    def test_corrupt_package_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            build = self.fixture(Path(temp))
            package_path = build / "handoff/staged-image.bin"
            package_path.write_bytes(package_path.read_bytes()[:-1] + b"X")
            with self.assertRaisesRegex(ValueError, "package header or embedded Image mismatch"):
                inspect_image(build)

    def test_wrong_architecture_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            build = self.fixture(Path(temp))
            (build / ".config").write_text("# CONFIG_MMU is not set\n")
            with self.assertRaisesRegex(ValueError, "not the expected ARM7EJ-S"):
                inspect_image(build)

    def test_enumeration_is_not_called_a_handshake(self):
        state = state_for_devices(usb_devices(Path("/not/a/sysfs/path")))
        self.assertIn("No supported", state)
        state = state_for_devices([("0e8d:0003", "MediaTek BootROM enumerated; protocol handshake unverified")])
        self.assertIn("handshake unverified", state)


    def test_resolve_default_persistent_gfh_picks_newest_valid(self):
        import os, time
        def make_gfh(path: Path, size: int = 0x600) -> None:
            buf = bytearray(size)
            buf[0:4] = b"MMM\x01"
            buf[8:17] = b"FILE_INFO"
            buf[0x1B] = 0
            struct.pack_into("<II", buf, 0x1C, 0x1000A000, size)
            struct.pack_into("<I", buf, 0x28, 0x5B0)
            struct.pack_into("<I", buf, 0x30, 0x5B0)
            struct.pack_into("<I", buf, 0x5B0, 0xEA000006)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(buf)

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            old = root / "old/lavos-gfh-0x00a000.bin"
            new = root / "new/lavos-xip-profile-f.gfh.bin"
            bad = root / "bad/corrupt.gfh.bin"
            make_gfh(old)
            make_gfh(new)
            bad.parent.mkdir(parents=True, exist_ok=True)
            bad.write_bytes(b"not a gfh")
            now = time.time()
            os.utime(old, (now - 100, now - 100))
            os.utime(new, (now - 10, now - 10))
            os.utime(bad, (now, now))
            prev = os.environ.pop("LAVOS_PERSISTENT_GFH", None)
            try:
                self.assertEqual(resolve_default_persistent_gfh(root), new)
            finally:
                if prev is not None:
                    os.environ["LAVOS_PERSISTENT_GFH"] = prev


if __name__ == "__main__":
    unittest.main()
