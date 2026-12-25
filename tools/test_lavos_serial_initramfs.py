"""Check the serial bFLT and mountpoint directories generated for initramfs."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class SerialInitramfsTests(unittest.TestCase):
    def test_manifest_has_mountpoint_for_each_init_mounted_filesystem(self):
        repo = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory(prefix="lavos-serial-init-") as tmp:
            output = Path(tmp)
            env = dict(os.environ)
            env.setdefault("CROSS_COMPILE", "arm-none-eabi-")
            subprocess.run(
                [sys.executable,
                 str(repo / "tools/mt6261/userspace/build_serial_init.py"),
                 str(output)],
                cwd=repo, env=env, check=True, capture_output=True, text=True)

            init = (output / "init").read_bytes()
            manifest = (output / "initramfs.list").read_text().splitlines()

        self.assertEqual(init[:4], b"bFLT")
        self.assertTrue(init.endswith(b"\x00"))
        self.assertIn("dir /dev 0755 0 0", manifest)
        self.assertIn("dir /proc 0555 0 0", manifest)
        self.assertIn("dir /sys 0555 0 0", manifest)


if __name__ == "__main__":
    unittest.main()
