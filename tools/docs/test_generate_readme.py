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

    def test_validate_ledgers_catches_duplicates_and_bad_states(self):
        bad_b = {"items": [{"id": "X", "state": "TODO"}, {"id": "X", "state": "BOGUS"}]}
        bad_o = {"items": [{"id": "O", "status": "NOPE"}]}
        errs = gr.validate_ledgers(bad_b, bad_o)
        self.assertEqual(len(errs), 3)

    def test_check_mode_passes_on_fresh_repo(self):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "tools" / "docs" / "generate_readme.py"), "--check"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr + proc.stdout)


if __name__ == "__main__":
    unittest.main()
