import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import build_gui_initramfs


class BuildGuiInitramfsTests(unittest.TestCase):
    def test_optional_timing_tool_is_audited_and_manifested(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            inputs = []
            for name in ("init", "lavshell", "lavsh", "busybox", "lavtime"):
                path = root / f"{name}.bflt"
                path.write_bytes(b"bFLT fixture")
                inputs.append(path)
            with patch.object(build_gui_initramfs.audit_bflt, "audit_bflt",
                              return_value={"passed": True}):
                manifest = build_gui_initramfs.build(
                    root / "out", *inputs[:4], "test retained shell", inputs[4])
            timing = next(x for x in manifest["entries"]
                          if x["guest_path"] == "/bin/lavtime")
            self.assertEqual(timing["bytes"], len(b"bFLT fixture"))
            self.assertIn("file /bin/lavtime ",
                          (root / "out/initramfs.list").read_text())
            saved = json.loads((root / "out/manifest.json").read_text())
            self.assertEqual(saved["shell_provenance"], "test retained shell")


if __name__ == "__main__":
    unittest.main()
