import unittest
import os
import pty
import threading
import time

from capture_timing import capture, make_report, parse_done_line


class CaptureTimingTests(unittest.TestCase):
    def test_parse_completion(self):
        line = (
            "LAVTIME-DONE samples=180 gpt4_wraps_observed=1 "
            "total_monotonic_ns=180500000000 total_realtime_ns=180500010000 "
            "total_uptime_ns=180490000000"
        )
        self.assertEqual(parse_done_line(line)["samples"], 180)
        self.assertEqual(parse_done_line("LAVTIME-START samples=180"), None)

    def test_reject_incomplete_completion(self):
        with self.assertRaises(ValueError):
            parse_done_line("LAVTIME-DONE samples=2 total_monotonic_ns=2000000000")

    def test_host_delta_is_independent_and_explicit(self):
        output = (
            "LAVTIME-DONE samples=1 gpt4_wraps_observed=0 "
            "total_monotonic_ns=1000000000 total_realtime_ns=1000000000 "
            "total_uptime_ns=1000000000\n"
        )
        report = make_report("/dev/ttyACM0", "/bin/lavtime 1", output,
                             10_000_000_000, 11_100_000_000,
                             20_000_000_000, 21_100_000_000)
        self.assertEqual(report["host_minus_guest_monotonic_ns"], 100_000_000)
        self.assertFalse(report["hardware_verified"])

    def test_capture_reads_a_completion_over_a_terminal(self):
        master, slave = pty.openpty()
        device = os.ttyname(slave)
        commands = []

        def guest():
            command = os.read(master, 128)
            commands.append(command)
            time.sleep(0.02)
            os.write(master, (
                "LAVTIME-DONE samples=1 gpt4_wraps_observed=0 "
                "total_monotonic_ns=1000000000 total_realtime_ns=1000000000 "
                "total_uptime_ns=1000000000\r\n"
            ).encode())

        worker = threading.Thread(target=guest)
        worker.start()
        try:
            result = capture(device, "/bin/lavtime 1", 2)
            self.assertEqual(result["guest"]["samples"], 1)
            self.assertGreater(result["host_elapsed_ns"], 0)
            self.assertFalse(result["hardware_verified"])
        finally:
            worker.join(timeout=2)
            os.close(master)
            os.close(slave)
        self.assertFalse(worker.is_alive())
        self.assertEqual(commands, [b"/bin/lavtime 1\n"])


if __name__ == "__main__":
    unittest.main()
