#!/usr/bin/env python3
"""Tests for deterministic system ROMFS and its complete file manifest."""

import hashlib
import tempfile
from pathlib import Path
import unittest

import build_rootfs


class BuildRootfsTests(unittest.TestCase):
    def test_manifest_records_bflt_links_directories_and_provenance(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            busybox = tmp / "busybox.bflt"
            busybox.write_bytes(b"bFLT" + (4).to_bytes(4, "big") + b"payload")
            shell = tmp / "lavsh.bflt"
            shell.write_bytes(b"bFLT" + (4).to_bytes(4, "big") + b"shell")
            image = tmp / "root.img"
            manifest_path = tmp / "root.manifest.json"
            manifest = build_rootfs.build_rootfs(
                image,
                {"bin/busybox": busybox, "bin/lavsh": shell},
                symlinks={"bin/sh": "busybox", "bin/echo": "busybox"},
                provenance={"bin/busybox": "BusyBox 1.36.1 test fixture"},
                manifest_out=manifest_path,
            )
            self.assertEqual(manifest["files"]["bin/busybox"]["executable_format"], "bFLT v4")
            self.assertEqual(manifest["files"]["bin/busybox"]["sha256"],
                             hashlib.sha256(busybox.read_bytes()).hexdigest())
            self.assertEqual(manifest["files"]["bin/busybox"]["provenance"],
                             "BusyBox 1.36.1 test fixture")
            self.assertEqual(manifest["files"]["bin/sh"]["type"], "symlink")
            self.assertEqual(manifest["files"]["bin/sh"]["target"], "busybox")
            self.assertEqual(manifest["files"]["bin"]["type"], "directory")
            self.assertEqual(manifest["files"]["dev/pts"]["type"], "directory")
            fstab = (
                "devtmpfs /dev devtmpfs defaults 0 0\n"
                "devpts /dev/pts devpts mode=620 0 0\n"
                "proc /proc proc defaults 0 0\n"
                "sysfs /sys sysfs defaults 0 0\n"
                "/dev/mmcblk0p1 / romfs ro 0 0\n"
                "tmpfs /tmp tmpfs size=262144 0 0\n"
            ).encode()
            self.assertEqual(manifest["files"]["etc/fstab"]["sha256"],
                             hashlib.sha256(fstab).hexdigest())
            self.assertEqual(manifest["disk_sha256"], hashlib.sha256(image.read_bytes()).hexdigest())

    def test_unsafe_paths_and_symlink_targets_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            source = tmp / "binary"
            source.write_bytes(b"bFLT")
            for destination, target in (("../escape", "busybox"),
                                        ("bin/sh", "../../escape"),
                                        ("/absolute", "busybox")):
                with self.subTest(destination=destination, target=target):
                    with self.assertRaises(ValueError):
                        build_rootfs.build_rootfs(
                            tmp / "out.img", {"bin/busybox": source},
                            symlinks={destination: target})


if __name__ == "__main__":
    unittest.main()
