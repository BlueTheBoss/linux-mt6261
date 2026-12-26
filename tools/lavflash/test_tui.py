"""Small pseudo-terminal smoke test for the curses view and resize path."""

from __future__ import annotations

import fcntl
import os
from pathlib import Path
import pty
import select
import struct
import subprocess
import sys
import termios
import time
import unittest


ROOT = Path(__file__).resolve().parents[2]


class LavFlashTuiTests(unittest.TestCase):
    def test_view_navigation_resize_and_clean_exit(self):
        master, slave = pty.openpty()
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 80, 0, 0))
        environment = dict(os.environ)
        environment["TERM"] = "xterm-256color"
        process = subprocess.Popen(
            [sys.executable, str(ROOT / "tools/lavflash.py"),
             "--out-root", str(ROOT / "build/out")],
            cwd=ROOT, env=environment, stdin=slave, stdout=slave, stderr=slave,
            close_fds=True,
        )
        os.close(slave)
        output = bytearray()
        deadline = time.monotonic() + 15
        sent_view = sent_quit = False
        quit_at = None
        try:
            while time.monotonic() < deadline and process.poll() is None:
                ready, _, _ = select.select([master], [], [], 0.1)
                if ready:
                    try:
                        output.extend(os.read(master, 8192))
                    except OSError:
                        break
                if not sent_view and b"LAVFLASH" in output:
                    os.write(master, b"3\x1b[B")
                    fcntl.ioctl(master, termios.TIOCSWINSZ,
                                struct.pack("HHHH", 30, 100, 0, 0))
                    sent_view = True
                    quit_at = time.monotonic() + 0.5
                if sent_view and not sent_quit and time.monotonic() >= quit_at:
                    os.write(master, b"q")
                    sent_quit = True
            self.assertEqual(process.poll(), 0)
            self.assertIn(b"LAVFLASH", output)
            self.assertIn(b"AUDITED BUILD OUTPUTS", output)
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=2)
            os.close(master)


if __name__ == "__main__":
    unittest.main()
