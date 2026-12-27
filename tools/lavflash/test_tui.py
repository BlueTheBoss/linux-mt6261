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
sys.path.insert(0, str(ROOT))
from tools.lavflash.tui import acceptance_result_total  # noqa: E402


class LavFlashTuiTests(unittest.TestCase):
    def test_acceptance_progress_counts_lcd_correctness_and_performance(self):
        self.assertEqual(acceptance_result_total(["lcd"]), 2)
        self.assertEqual(acceptance_result_total([
            "boot", "memory", "libc", "lcd", "keypad", "led", "rtc",
            "battery", "usb", "mmc", "lavvm", "pty", "timer", "stability",
        ]), 15)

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
            if sent_quit:
                process.wait(timeout=2)
            self.assertEqual(process.poll(), 0)
            self.assertIn(b"LAVFLASH", output)
            self.assertIn(b"AUDITED BUILD OUTPUTS", output)
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=2)
            os.close(master)

    def test_hardware_acceptance_view_exposes_readiness_fields(self):
        master, slave = pty.openpty()
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 100, 0, 0))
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
                    os.write(master, b"0")
                    sent_view = True
                    quit_at = time.monotonic() + 0.5
                if sent_view and not sent_quit and time.monotonic() >= quit_at:
                    os.write(master, b"q")
                    sent_quit = True
            if sent_quit:
                process.wait(timeout=2)
            self.assertEqual(process.poll(), 0)
            for expected in (b"HARDWARE ACCEPTANCE", b"Current test:", b"Progress:",
                             b"Passed:", b"Elapsed:", b"Artifact:",
                             b"User interaction:", b"Report:"):
                self.assertIn(expected, output)
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=2)
            os.close(master)


if __name__ == "__main__":
    unittest.main()
