#!/usr/bin/env python3
"""Tests for the clean kernel output comparison tool."""

from pathlib import Path
import tempfile
import unittest

from compare_kernel_builds import ARTIFACTS, compare


class KernelBuildComparisonTests(unittest.TestCase):
    def test_equal_builds_report_all_required_artifacts(self):
        with tempfile.TemporaryDirectory(prefix="lavos-repro-") as tmp:
            root = Path(tmp)
            first = root / "first"
            second = root / "second"
            for directory in (first, second):
                for relative in ARTIFACTS:
                    path = directory / relative
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(relative.encode())

            report = compare(first, second)

        self.assertTrue(report["identical"])
        self.assertTrue(all(report["artifact_matches"].values()))
        self.assertEqual(set(report["artifact_matches"]), set(ARTIFACTS))

    def test_mismatched_image_is_reported_without_hiding_other_matches(self):
        with tempfile.TemporaryDirectory(prefix="lavos-repro-") as tmp:
            root = Path(tmp)
            first = root / "first"
            second = root / "second"
            for directory in (first, second):
                for relative in ARTIFACTS:
                    path = directory / relative
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(b"same")
            (second / "arch/arm/boot/Image").write_bytes(b"different")

            report = compare(first, second)

        self.assertFalse(report["identical"])
        self.assertFalse(report["artifact_matches"]["arch/arm/boot/Image"])
        self.assertTrue(report["artifact_matches"]["vmlinux"])


if __name__ == "__main__":
    unittest.main()
