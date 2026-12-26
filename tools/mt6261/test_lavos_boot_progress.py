"""Host-only tests for streamed loader progress events."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools.mt6261 import lavos_boot


class LoaderProgressTests(unittest.TestCase):
    def test_completed_chunks_stream_to_log_and_timeline(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            helper = root / "fake-mtk-dump"
            helper.write_text(
                "#!/usr/bin/env python3\n"
                "print('RAM transfer start bytes=131072', flush=True)\n"
                "print('RAM transfer bytes=65536/131072', flush=True)\n"
                "print('RAM transfer bytes=131072/131072', flush=True)\n"
                "print('RAM transfer verified bytes=131072', flush=True)\n")
            helper.chmod(0o755)
            session_dir = root / "session"
            session_dir.mkdir()
            session = lavos_boot.Session(session_dir)
            try:
                with patch.object(lavos_boot, "MTK_DUMP", helper):
                    session.run("send_da", "payload.bin", "0x200000", "0")
            finally:
                session.close()

            events = [json.loads(line) for line in
                      (session_dir / "boot-events.jsonl").read_text().splitlines()]
            progress = [item for item in events if item["event"] == "ram_transfer_progress"]
            self.assertEqual([item["transferred_bytes"] for item in progress], [65536, 131072])
            self.assertTrue(all(item["total_bytes"] == 131072 for item in progress))
            self.assertEqual(sum(item["event"] == "ram_transfer_verified" for item in events), 1)
            logged = (session_dir / "command-01.stdout").read_text()
            self.assertIn("RAM transfer bytes=131072/131072", logged)


if __name__ == "__main__":
    unittest.main()
