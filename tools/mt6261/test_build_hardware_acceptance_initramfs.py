#!/usr/bin/env python3
"""Tests for the bounded Hardware Acceptance initramfs interface."""

import unittest
import json
import tempfile
from pathlib import Path

import build_hardware_acceptance_initramfs as hwa


class HardwareAcceptanceInitramfsTests(unittest.TestCase):
    def test_busybox_applet_paths_are_available_to_execve(self):
        self.assertEqual(hwa.busybox_symlink_entries(), [
            "slink /bin/cat busybox 0777 0 0",
            "slink /bin/echo busybox 0777 0 0",
            "slink /bin/env busybox 0777 0 0",
            "slink /bin/false busybox 0777 0 0",
            "slink /bin/grep busybox 0777 0 0",
            "slink /bin/true busybox 0777 0 0",
        ])

    def test_acceptance_marker_keeps_diagnostics_in_ram_root(self):
        with tempfile.TemporaryDirectory(dir=hwa.ROOT / "build/out") as directory:
            manifest = hwa.build(Path(directory))
            root = Path(directory)
            entries = (root / "initramfs.list").read_text().splitlines()
            marker = next(line for line in entries
                          if line.startswith("file /etc/lavos-hardware-acceptance "))
            self.assertTrue(Path(marker.split()[2]).is_file())
            self.assertTrue(manifest["runtime_policy"]["ram_root_when_sd_present"])
            persisted = json.loads((root / "diagnostic-manifest.json").read_text())
            self.assertTrue(persisted["runtime_policy"]["ram_root_when_sd_present"])


if __name__ == "__main__":
    unittest.main()
