"""Host tests for LavFlash artifact and USB-state discovery."""

from pathlib import Path
import json
import struct
import tempfile
import unittest
import zlib

from lavflash.core import inspect_image, state_for_devices, usb_devices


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


if __name__ == "__main__":
    unittest.main()
