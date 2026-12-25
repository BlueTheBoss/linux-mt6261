"""Host tests for LavOS application package creation and validation."""

import hashlib
import importlib.util
import json
from pathlib import Path
import stat
import tempfile
import unittest
from unittest import mock
import warnings
import zipfile

SPEC = importlib.util.spec_from_file_location(
    "lavos_app_package", Path(__file__).with_name("lavos_app_package.py"))
app_package = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(app_package)


class LavosAppPackageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.source = self.root / "app"
        (self.source / "bin").mkdir(parents=True)
        (self.source / "res").mkdir()
        (self.source / "app.json").write_text(json.dumps({
            "app_id": "lavos.notes", "version": "0.1.0", "name": "Notes",
            "entry": "bin/notes.bflt", "license": "GPL-2.0-or-later",
            "minimum_system": "0.1", "memory_limit_kib": 96,
        }), encoding="utf-8")
        (self.source / "bin/notes.bflt").write_bytes(b"\x62\x46\x4c\x54\x00\xff")
        (self.source / "bin/notes.bflt").chmod(0o755)
        (self.source / "res/data.bin").write_bytes(bytes(range(256)) * 3)
        self.package = self.root / "notes.lapp"

    def tearDown(self):
        self.temp.cleanup()

    def test_pack_is_deterministic_and_verifies_all_files(self):
        result = app_package.pack(self.source, self.package)
        self.assertTrue(result["verified"])
        self.assertEqual(result["file_count"], 2)
        first_digest = hashlib.sha256(self.package.read_bytes()).digest()
        second = self.root / "second.lapp"
        app_package.pack(self.source, second)
        self.assertEqual(hashlib.sha256(second.read_bytes()).digest(), first_digest)
        with zipfile.ZipFile(self.package) as archive:
            manifest = json.loads(archive.read(app_package.MANIFEST_MEMBER))
        self.assertEqual(manifest["entry"], "bin/notes.bflt")

    def test_extract_preserves_binary_data_and_entry_mode(self):
        app_package.pack(self.source, self.package)
        destination = self.root / "unpacked"
        result = app_package.extract(self.package, destination)
        self.assertEqual(result["extracted_to"], str(destination))
        self.assertEqual((destination / "res/data.bin").read_bytes(),
                         bytes(range(256)) * 3)
        self.assertEqual(stat.S_IMODE((destination / "bin/notes.bflt").stat().st_mode),
                         0o755)

    def test_existing_output_and_destination_are_never_overwritten(self):
        self.package.write_bytes(b"keep")
        with self.assertRaisesRegex(app_package.PackageError, "output already"):
            app_package.pack(self.source, self.package)
        app_package.pack(self.source, self.root / "valid.lapp")
        destination = self.root / "already"
        destination.mkdir()
        (destination / "keep").write_text("keep")
        with self.assertRaisesRegex(app_package.PackageError, "destination already"):
            app_package.extract(self.root / "valid.lapp", destination)
        self.assertEqual((destination / "keep").read_text(), "keep")

    def test_destination_created_during_extract_is_not_replaced(self):
        app_package.pack(self.source, self.package)
        destination = self.root / "raced-destination"
        publish = app_package._publish_directory_no_replace

        def create_destination_then_publish(source, target):
            target.mkdir()
            (target / "keep").write_text("concurrent owner", encoding="utf-8")
            publish(source, target)

        with mock.patch.object(app_package, "_publish_directory_no_replace",
                               side_effect=create_destination_then_publish):
            with self.assertRaisesRegex(app_package.PackageError, "appeared during publish"):
                app_package.extract(self.package, destination)
        self.assertEqual((destination / "keep").read_text(encoding="utf-8"),
                         "concurrent owner")

    def test_source_symlink_and_non_executable_entry_are_rejected(self):
        (self.source / "res/link").symlink_to(self.source / "res/data.bin")
        with self.assertRaisesRegex(app_package.PackageError, "non-regular"):
            app_package.pack(self.source, self.package)
        (self.source / "res/link").unlink()
        (self.source / "bin/notes.bflt").chmod(0o644)
        with self.assertRaisesRegex(app_package.PackageError, "executable source mode"):
            app_package.pack(self.source, self.package)

    def test_duplicate_json_keys_are_rejected_in_source_and_archive(self):
        (self.source / "app.json").write_text(
            '{"app_id":"lavos.other","app_id":"lavos.notes",'
            '"version":"0.1.0","name":"Notes",'
            '"entry":"bin/notes.bflt","license":"MIT"}', encoding="utf-8")
        with self.assertRaisesRegex(app_package.PackageError, "duplicate key: app_id"):
            app_package.pack(self.source, self.package)

        (self.source / "app.json").write_text(json.dumps({
            "app_id": "lavos.notes", "version": "0.1.0", "name": "Notes",
            "entry": "bin/notes.bflt", "license": "MIT",
        }), encoding="utf-8")
        app_package.pack(self.source, self.package)
        members = []
        with zipfile.ZipFile(self.package) as archive:
            for info in archive.infolist():
                members.append((info.filename, archive.read(info.filename),
                                app_package._member_mode(info)))
        duplicate_manifest = self.root / "duplicate-key.lapp"
        with zipfile.ZipFile(duplicate_manifest, "w", compression=zipfile.ZIP_STORED) as archive:
            for name, data, mode in members:
                if name == app_package.MANIFEST_MEMBER:
                    data = data.decode("utf-8").replace(
                        '"app_id":', '"app_id":"shadow","app_id":', 1).encode("utf-8")
                archive.writestr(app_package._zip_info(name, mode), data)
        with self.assertRaisesRegex(app_package.PackageError, "duplicate key: app_id"):
            app_package.verify(duplicate_manifest)

    def test_archive_path_traversal_duplicate_and_checksum_tampering_rejected(self):
        app_package.pack(self.source, self.package)
        entries = []
        with zipfile.ZipFile(self.package) as archive:
            entries = [(info.filename, archive.read(info), info.external_attr)
                       for info in archive.infolist()]
        manifest = json.loads(next(data for name, data, _mode in entries
                                   if name == app_package.MANIFEST_MEMBER))
        manifest["files"][0]["path"] = "../escape"
        traversal = self.root / "traversal.lapp"
        with zipfile.ZipFile(traversal, "w", compression=zipfile.ZIP_STORED) as archive:
            archive.writestr(app_package._zip_info(app_package.MANIFEST_MEMBER, 0o644),
                             app_package._canonical_json(manifest))
            for name, data, mode in entries:
                if name != app_package.MANIFEST_MEMBER:
                    info = zipfile.ZipInfo(name)
                    info.create_system = 3
                    info.external_attr = mode
                    archive.writestr(info, data)
        with self.assertRaisesRegex(app_package.PackageError, "unsafe component"):
            app_package.verify(traversal)

        duplicate = self.root / "duplicate.lapp"
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            with zipfile.ZipFile(duplicate, "w", compression=zipfile.ZIP_STORED) as archive:
                for name, data, mode in entries:
                    info = zipfile.ZipInfo(name)
                    info.create_system = 3
                    info.external_attr = mode
                    archive.writestr(info, data)
                info = zipfile.ZipInfo(entries[1][0])
                info.create_system = 3
                info.external_attr = entries[1][2]
                archive.writestr(info, entries[1][1])
        with self.assertRaisesRegex(app_package.PackageError, "duplicate"):
            app_package.verify(duplicate)

        corrupt = self.root / "corrupt.lapp"
        with zipfile.ZipFile(corrupt, "w", compression=zipfile.ZIP_STORED) as archive:
            for name, data, mode in entries:
                info = zipfile.ZipInfo(name)
                info.create_system = 3
                info.external_attr = mode
                if name != app_package.MANIFEST_MEMBER:
                    data = bytes([data[0] ^ 1]) + data[1:]
                archive.writestr(info, data)
        with self.assertRaisesRegex(app_package.PackageError, "checksum mismatch"):
            app_package.verify(corrupt)


if __name__ == "__main__":
    unittest.main()
