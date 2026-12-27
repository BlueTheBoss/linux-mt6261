#!/usr/bin/env python3
"""Tests for actual Linux guest orchestration and partial-session records."""

import unittest

import run_lavtest_guest_e2e as e2e
from lavtest import TARGET_RESULTS


class LavTestGuestE2ETests(unittest.TestCase):
    def test_host_targets_match_native_lavtest_interface(self):
        self.assertEqual(set(e2e.TARGETS), set(TARGET_RESULTS))
        pairs = e2e.expected_test_pairs(["all"])
        self.assertEqual(len(pairs), 15)
        self.assertIn(("HW-05", "OPT-07"), pairs)

    def test_partial_all_suite_records_each_missing_result_as_aborted(self):
        records, issue = e2e.collect_guest_results(
            "", ["all"], "emu-partial", "a" * 64)
        self.assertIsNotNone(issue)
        self.assertEqual(len(records), 15)
        self.assertTrue(all(record["state"] == "ABORTED" for record in records))
        self.assertEqual({record["id"] for record in records},
                         {test_id for rows in TARGET_RESULTS.values()
                          for test_id, _ in rows})

    def test_selected_profile_identity_is_validated_in_live_guest_records(self):
        session = "emu-profile"
        artifact = "a" * 64
        rows = []
        for test_id, requirement in TARGET_RESULTS["lcd"]:
            rows.append(
                f"LAVTEST|2|{session}|{test_id}|{requirement}|HW-LCD-A|{artifact}|"
                "start|IN_PROGRESS|10|0|started|||none|actual_linux_guest")
            rows.append(
                f"LAVTEST|2|{session}|{test_id}|{requirement}|HW-LCD-A|{artifact}|"
                "complete|PASS|10|20|ok|||clean|actual_linux_guest")
        records, issue = e2e.collect_guest_results(
            "\n".join(rows), ["lcd"], session, artifact, "HW-LCD-A")
        self.assertIsNone(issue)
        self.assertEqual([record["profile"] for record in records],
                         ["HW-LCD-A", "HW-LCD-A"])

    def test_guest_profile_requires_every_result_to_pass(self):
        passed = [{"state": "PASS"}, {"state": "PASS"}]
        pending = [{"state": "PASS"}, {"state": "USER_CONFIRMATION_REQUIRED"}]
        self.assertTrue(e2e.guest_profile_passed(0, None, passed))
        self.assertFalse(e2e.guest_profile_passed(0, None, pending))
        self.assertFalse(e2e.guest_profile_passed(0, "truncated protocol", passed))
        self.assertFalse(e2e.guest_profile_passed(1, None, passed))
        self.assertFalse(e2e.guest_profile_passed(0, None, []))

    def test_lcd_model_validator_checks_ordered_rectangles_and_rgb565_pixels(self):
        windows = e2e.expected_lcd_rect_windows()
        self.assertEqual(len(windows), 18)
        self.assertEqual(e2e.expected_lcd_framebuffer_sha256(),
                         "72ee04df49b4c04c4c13868abf85324c3892d098dce417eedb517b965ea25f2a")
        lcd = {
            "window_history": windows,
            "pixel_bytes_written": 313600,
            "ramwr_start_count": 49,
            "pixel_overflow": 0,
            "framebuffer_sha256": e2e.expected_lcd_framebuffer_sha256(),
        }
        result = e2e.validate_lcd_model({"virtual_lcd": lcd})
        self.assertTrue(result["passed"])
        lcd["ramwr_start_count"] += 1
        self.assertFalse(e2e.validate_lcd_model({"virtual_lcd": lcd})["passed"])


if __name__ == "__main__":
    unittest.main()
