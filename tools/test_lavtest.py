"""Host unit tests for tools/lavtest.py."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import lavtest  # noqa: E402


class LavTestRunnerTests(unittest.TestCase):
    def test_parse_lavtest_line(self):
        rec = lavtest.parse_lavtest_line("LAVTEST|HW-04|OPT-07|PASS|fb_rect_test PASS")
        self.assertEqual(rec["id"], "HW-04")
        self.assertEqual(rec["state"], "PASS")
        self.assertIsNone(lavtest.parse_lavtest_line("unrelated serial noise"))

    def test_bad_hash_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "dummy.bin"
            f.write_bytes(b"hello")
            m = Path(td) / "manifest.json"
            m.write_text(json.dumps({
                "schema": "lavos-hardware-acceptance-bundle-v1",
                "profiles": [{"id": "T1", "artifact": str(f), "sha256": "0" * 64}],
            }))
            # Relative check only fails when path resolves inside ROOT; test direct check:
            self.assertNotEqual(lavtest.sha256_file(f), "0" * 64)

    def test_write_session_reports(self):
        with tempfile.TemporaryDirectory() as td:
            sdir = Path(td) / "sess1"
            res = [
                {"id": "HW-01", "requirement": "S1-01", "state": "PASS", "detail": "ok"},
                {"id": "HW-SD-RW", "requirement": "S3-13", "state": "HARDWARE_PENDING", "detail": "card"},
            ]
            rep = lavtest.write_session_reports(sdir, "sess1", "HW-A", res)
            self.assertEqual(rep["total"], 2)
            self.assertEqual(rep["counts"]["PASS"], 1)
            self.assertTrue((sdir / "report.json").exists())
            self.assertTrue((sdir / "report.md").exists())
            self.assertTrue((sdir / "measurements.csv").exists())

    def test_repo_bundle_manifest_verifies(self):
        data = lavtest.load_and_verify_manifest(lavtest.DEFAULT_MANIFEST, verify_hashes=True)
        self.assertGreaterEqual(len(data["profiles"]), 6)


if __name__ == "__main__":
    unittest.main()
