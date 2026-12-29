#!/usr/bin/env python3
"""Host tests for the LVGL-independent native app manifest parser."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "userspace/lavsdk/src/lavsdk_manifest.c"
TEST_SOURCE = ROOT / "userspace/lavsdk/tests/lavsdk_manifest_test.c"
INCLUDE = ROOT / "userspace/lavsdk/include"


class LavSdkManifestTests(unittest.TestCase):
    def test_valid_and_malformed_manifests(self):
        with tempfile.TemporaryDirectory(prefix="lavsdk-manifest-") as tmp:
            binary = Path(tmp) / "test-manifest"
            subprocess.run(
                [os.environ.get("CC", "cc"), "-std=c99", "-Wall", "-Wextra",
                 "-Werror", f"-I{INCLUDE}", str(SOURCE), str(TEST_SOURCE),
                 "-o", str(binary)],
                check=True,
            )
            result = subprocess.run([str(binary)], check=True, text=True,
                                    capture_output=True)
        self.assertEqual(result.stdout.strip(), "lavsdk manifest cases passed")


if __name__ == "__main__":
    unittest.main()
