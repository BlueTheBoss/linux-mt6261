#!/usr/bin/env python3
"""Build and exercise the Linux keypad PAL's configurable repeat timing."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]


class KeyRepeatTests(unittest.TestCase):
    def test_linux_keypad_repeat_timing(self):
        with tempfile.TemporaryDirectory(prefix="lav-kpd-repeat-test-") as tmp:
            binary = Path(tmp) / "test-kpd-repeat"
            subprocess.run(
                [os.environ.get("CC", "cc"), "-std=c99", "-D_POSIX_C_SOURCE=200809L",
                 "-Wall", "-Wextra",
                 "-Werror", "-I", str(ROOT / "userspace/lavui/include"),
                 str(ROOT / "userspace/lavui/src/pal_linux_kpd.c"),
                 str(ROOT / "userspace/lavui/tests/pal_linux_kpd_repeat_test.c"),
                 "-o", str(binary)],
                check=True,
            )
            result = subprocess.run([str(binary)], check=True, text=True,
                                    capture_output=True)
        self.assertEqual(result.stdout.strip(), "Linux keypad repeat cases passed")


if __name__ == "__main__":
    unittest.main()
