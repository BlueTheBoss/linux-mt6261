#!/usr/bin/env python3
"""Compile and exercise the LavOS calculator core without LVGL."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "userspace/lavshell/src/lavcalc.c"
INCLUDE = ROOT / "userspace/lavshell/include"
TEST_SOURCE = ROOT / "userspace/lavshell/tests/lavcalc_test.c"


class LavCalcTests(unittest.TestCase):
    def test_parser_bounds_precedence_formatting_and_errors(self):
        with tempfile.TemporaryDirectory(prefix="lavcalc-test-") as tmp:
            root = Path(tmp)
            binary = root / "test-lavcalc"
            subprocess.run(
                [os.environ.get("CC", "cc"), "-std=c99", "-Wall", "-Wextra",
                 "-Werror", f"-I{INCLUDE}", str(SOURCE), str(TEST_SOURCE),
                 "-o", str(binary)],
                check=True,
            )
            result = subprocess.run([str(binary)], check=True, text=True,
                                    capture_output=True)

        self.assertEqual(result.stdout.strip(), "lavcalc cases passed")


if __name__ == "__main__":
    unittest.main()
