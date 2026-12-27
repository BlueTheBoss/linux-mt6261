"""Host unit tests for tools/docs/generate_readme.py."""

import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "docs"))
import generate_readme as gr  # noqa: E402


class GenerateReadmeTests(unittest.TestCase):
    def test_svg_bar_is_deterministic_and_bounded(self):
        s1 = gr.render_svg_bar("Test", 10, 20, "#111111")
        s2 = gr.render_svg_bar("Test", 10, 20, "#111111")
        self.assertEqual(s1, s2)
        self.assertIn("50%", s1)
        self.assertIn("<svg", s1)
        s_zero = gr.render_svg_bar("Zero", 0, 0, "#111111")
        self.assertIn("0%", s_zero)

    def test_validate_ledgers_catches_duplicates_and_bad_states(self):
        bad_b = {"items": [{"id": "X", "state": "TODO"}, {"id": "X", "state": "BOGUS"}]}
        bad_o = {"items": [{"id": "O", "status": "NOPE"}]}
        errs = gr.validate_ledgers(bad_b, bad_o)
        self.assertEqual(len(errs), 3)

    def test_compute_stats_separates_host_emu_and_physical_and_excludes_na(self):
        backlog = {
            "items": [
                {"id": "A", "state": "HOST_VALIDATED"},
                {"id": "B", "state": "EMULATOR_VALIDATED"},
                {"id": "C", "state": "HARDWARE_VERIFIED"},
                {"id": "D", "state": "BLOCKED"},
                {"id": "E", "state": "DEFERRED"},
                {"id": "F", "state": "SUPERSEDED"},
                {"id": "G", "state": "NOT_APPLICABLE"},
            ]
        }
        opt = {
            "items": [
                {"id": "O1", "canonical_id": "S1", "title": "t1", "status": "EMULATOR_VALIDATED", "physical_status": "HARDWARE_PENDING"},
                {"id": "O2", "canonical_id": "S2", "title": "t2", "status": "SOURCE_SUPPORTED", "physical_status": "HARDWARE_PENDING"},
                {"id": "O3", "canonical_id": "S3", "title": "t3", "status": "HARDWARE_VERIFIED", "physical_status": "HARDWARE_VERIFIED"},
            ]
        }
        st = gr.compute_stats(backlog, opt)
        self.assertEqual(st["b_total"], 5)
        self.assertEqual(st["b_val"], 3)
        self.assertEqual(st["b_emu_plus"], 2)
        self.assertEqual(st["b_hw"], 1)
        self.assertEqual(st["b_blocked"], 1)
        self.assertEqual(st["b_deferred"], 1)
        self.assertEqual(st["o_total"], 3)
        self.assertEqual(st["o_val"], 2)
        self.assertEqual(st["o_hw"], 1)

    def test_check_mode_passes_on_fresh_repo(self):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "tools" / "docs" / "generate_readme.py"), "--check"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr + proc.stdout)


if __name__ == "__main__":
    unittest.main()
