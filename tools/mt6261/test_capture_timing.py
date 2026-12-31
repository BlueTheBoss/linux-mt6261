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

    def test_sample_span_exposes_unadjusted_serial_residual(self):
        output = (
            "LAVTIME-DONE samples=3 gpt4_wraps_observed=0 "
            "total_monotonic_ns=300 total_realtime_ns=300 total_uptime_ns=300\n"
        )
        sample_lines = [
            (1, 100, 1_000, 100),
            (2, 110, 1_210, 230),
            (3, 90, 1_400, 350),
        ]
        report = make_report(
            "/dev/ttyACM0", "/bin/lavtime 3", output,
            10_000, 13_000, 20_000, 23_000,
            [{"line": (f"LAVTIME-SAMPLE index={index} monotonic_elapsed_ns={elapsed} "
                       f"monotonic_end_ns={end} gpt4_end=0x{index * 100:08x} "
                       f"gpt1_irq_end={index}"),
              "host_monotonic_ns": received}
             for index, elapsed, received, end in sample_lines],
            10_050,
        )
        comparison = report["sample_transport_comparison"]
        self.assertEqual(comparison["sample_lines_received"], 3)
        self.assertTrue(comparison["all_guest_sample_lines_received"])
        self.assertEqual(comparison["host_sample_span_ns"], 400)
        self.assertEqual(comparison["guest_aligned_interval_sum_ns"], 200)
        self.assertEqual(comparison["guest_sample_span_ns"], 250)
        self.assertEqual(comparison["guest_inter_sample_gap_ns"], 50)
        self.assertEqual(comparison["host_minus_guest_aligned_ns"], 150)
        self.assertEqual(comparison["guest_minus_host_ppm"], -375000)
        self.assertEqual(comparison["gpt4_ticks_across_sample_span"], 200)
        self.assertEqual(comparison["gpt1_irqs_across_sample_span"], 2)
        self.assertEqual(report["host_command_write_ns"], 50)
        self.assertIn("no transport correction", comparison["interpretation"])

    def test_incomplete_and_batched_streams(self):
        output = ("LAVTIME-DONE samples=3 gpt4_wraps_observed=0 "
                  "total_monotonic_ns=300 total_realtime_ns=300 total_uptime_ns=300\n")
        for indices in ([], [1, 2], [1, 1, 3], [1, 3, 2], [1, 2, 3, 4], [1, 2, 3]):
            with self.subTest(indices=indices):
                lines = [{"line": (f"LAVTIME-SAMPLE index={i} monotonic_elapsed_ns=100 "
                                   f"monotonic_end_ns={i * 100}"),
                          "host_monotonic_ns": 1000} for i in indices]
                result = make_report("pty", "lavtime 3", output, 0, 2000, 0, 2000, lines)
                comparison = result["sample_transport_comparison"]
                self.assertEqual(comparison["all_guest_sample_lines_received"],
                                 indices == [1, 2, 3])
                self.assertNotIn("guest_minus_host_ppm", comparison)
                self.assertEqual(comparison["batched_intervals"], max(0, len(indices) - 1))

    def test_long_captures_include_inter_sample_gaps(self):
        for count in (60, 180):
            with self.subTest(count=count):
                output = (f"LAVTIME-DONE samples={count} gpt4_wraps_observed=0 "
                          "total_monotonic_ns=200000000000 total_realtime_ns=200000000000 "
                          "total_uptime_ns=200000000000\n")
                lines = [{"line": (f"LAVTIME-SAMPLE index={i} monotonic_elapsed_ns=1000000000 "
                                   f"monotonic_end_ns={i * 1001000000}"),
                          "host_monotonic_ns": i * 1001000000 + 2000000}
                         for i in range(1, count + 1)]
                result = make_report("pty", "lavtime", output, 0, 200000000000,
                                     0, 200000000000, lines)
                comparison = result["sample_transport_comparison"]
                self.assertEqual(comparison["guest_minus_host_ppm"], 0)
                self.assertEqual(comparison["guest_inter_sample_gap_ns"], (count - 1) * 1000000)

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
