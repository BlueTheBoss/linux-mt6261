#!/usr/bin/env python3
"""Compile and exercise LavStore path, error, and volatility handling."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "userspace/lavshell/src/lavstore.c"
INCLUDE = ROOT / "userspace/lavshell/include"
TEST_SOURCE = ROOT / "userspace/lavshell/tests/lavstore_test.c"


class LavStoreTests(unittest.TestCase):
    def test_paths_errors_and_invalid_override_fallback(self):
        with tempfile.TemporaryDirectory(prefix="lavstore-host-test-") as tmp:
            binary = Path(tmp) / "test-lavstore"
            subprocess.run(
                [os.environ.get("CC", "cc"), "-std=c99", "-Wall", "-Wextra",
                 "-Werror", f"-I{INCLUDE}", str(SOURCE), str(TEST_SOURCE),
                 "-Wl,--wrap=write",
                 "-Wl,--wrap=fsync", "-Wl,--wrap=rename",
                 "-o", str(binary)],
                check=True,
            )
            result = subprocess.run([str(binary)], check=True, text=True,
                                    capture_output=True)

        self.assertEqual(result.stdout.strip(), "lavstore cases passed")


if __name__ == "__main__":
    unittest.main()
