"""Host tests for LavFlash artifact and USB-state discovery."""

from pathlib import Path
import json
import struct
import tempfile
import unittest
import zlib

from lavflash.core import (
    inspect_image,
    resolve_default_persistent_gfh,
    resolve_manifest_artifact,
    state_for_devices,
    usb_devices,
)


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


    def test_resolve_manifest_artifact_verifies_hash_and_classification(self):
        import hashlib, os

        def make_gfh(path: Path, size: int = 0x600) -> str:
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
            return hashlib.sha256(buf).hexdigest()

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            good = root / "prod/profile-f.gfh.bin"
            good_sha = make_gfh(good)
            manifest = root / "manifest.json"
            manifest.write_text(json.dumps({
                "schema": "lavos-persistent-artifact-manifest-v1",
                "active_product": "prod",
                "artifacts": {
                    "prod": {
                        "path": "prod/profile-f.gfh.bin",
                        "source_revision": "db27640",
                        "profile": "F",
                        "classification": "known_good_physical",
                        "size_bytes": 0x600,
                        "sha256": good_sha,
                        "slot_start": "0x00a000",
                        "slot_end": "0x1fc000",
                    },
                },
            }))
            path, meta = resolve_manifest_artifact(manifest_path=manifest, repo_root=root)
            self.assertEqual(path, good)
            self.assertEqual(meta["classification"], "known_good_physical")

            original = json.loads(manifest.read_text())
            entry = original["artifacts"]["prod"]
            for field in ("size_bytes", "sha256", "slot_start", "slot_end",
                          "source_revision", "profile", "classification"):
                with self.subTest(missing=field):
                    incomplete = dict(entry)
                    del incomplete[field]
                    manifest.write_text(json.dumps({**original, "artifacts": {"prod": incomplete}}))
                    with self.assertRaises(ValueError):
                        resolve_manifest_artifact(manifest_path=manifest, repo_root=root)
            for field, value in (("sha256", ""), ("size_bytes", True),
                                 ("slot_end", "0x200000"), ("classification", "unknown"),
                                 ("recovery_compatible", False)):
                with self.subTest(field=field):
                    invalid = {**entry, field: value}
                    manifest.write_text(json.dumps({**original, "artifacts": {"prod": invalid}}))
                    with self.assertRaises(ValueError):
                        resolve_manifest_artifact(manifest_path=manifest, repo_root=root)
            manifest.write_text(json.dumps({**original, "slot_max_bytes": 0x400000}))
            with self.assertRaisesRegex(ValueError, "slot_max_bytes"):
                resolve_manifest_artifact(manifest_path=manifest, repo_root=root)
            manifest.write_text(json.dumps(original).replace(
                '"active_product":', '"active_product": "exp", "active_product":'))
            with self.assertRaisesRegex(ValueError, "duplicate manifest field"):
                resolve_manifest_artifact(manifest_path=manifest, repo_root=root)
            manifest.write_text(json.dumps(original))
            for branch in (0xea000012, 0xeafffffd, 0xfa000006, 0x0a000006):
                with self.subTest(branch=hex(branch)):
                    data = bytearray(good.read_bytes())
                    struct.pack_into("<I", data, 0x5b0, branch)
                    good.write_bytes(data)
                    entry["sha256"] = hashlib.sha256(data).hexdigest()
                    manifest.write_text(json.dumps(original))
                    with self.assertRaisesRegex(ValueError, "branch target|unconditional ARM B"):
                        resolve_manifest_artifact(manifest_path=manifest, repo_root=root)
            make_gfh(good)
            entry["sha256"] = good_sha
            manifest.write_text(json.dumps(original))

            # Tampered hash must be rejected.
            good.write_bytes(good.read_bytes()[:-1] + b"\x01")
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                resolve_manifest_artifact(manifest_path=manifest, repo_root=root)

            # Experimental/deprecated active_product must be rejected.
            good_sha = make_gfh(good)
            manifest.write_text(json.dumps({
                "schema": "lavos-persistent-artifact-manifest-v1",
                "active_product": "exp",
                "artifacts": {
                    "exp": {
                        "path": "prod/profile-f.gfh.bin",
                        "classification": "experimental",
                        "size_bytes": 0x600,
                        "sha256": good_sha,
                        "slot_start": "0x00a000",
                        "slot_end": "0x1fc000",
                    },
                },
            }))
            with self.assertRaisesRegex(ValueError, "disallowed classification"):
                resolve_manifest_artifact(manifest_path=manifest, repo_root=root)

            prev = os.environ.pop("LAVOS_PERSISTENT_GFH", None)
            try:
                with self.assertRaisesRegex(ValueError, "disallowed classification"):
                    resolve_default_persistent_gfh(root, manifest_path=manifest)
            finally:
                if prev is not None:
                    os.environ["LAVOS_PERSISTENT_GFH"] = prev

    def test_canonical_repo_manifest_resolves_profile_f_next(self):
        path, meta = resolve_manifest_artifact()
        self.assertEqual(meta["manifest_key"], "profile-f-next")
        self.assertEqual(meta["classification"], "known_good_physical")
        self.assertEqual(meta["size"], 1822720)
        self.assertTrue(path.is_file())


if __name__ == "__main__":
    unittest.main()
