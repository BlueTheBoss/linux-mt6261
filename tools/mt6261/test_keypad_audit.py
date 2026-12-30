"""Host checks for the recorded Linux input-event keypad acceptance log."""

import struct
import unittest

from keypad_audit import HEADER, ORDER, decode


def transcript(events):
    rows = [struct.pack("<iiHHi", sec, usec, kind, code, value).hex()
            for sec, usec, kind, code, value in events]
    body = "\n".join(" ".join(rows[i][j:j + 2] for j in range(0, 32, 2))
                     for i in range(len(rows)))
    return HEADER + b"\n" + body.encode("ascii") + b"\nlavos> "


class KeypadAuditTests(unittest.TestCase):
    def test_full_scan_matches_documented_linux_keycodes_and_releases(self):
        events = []
        timestamp = 0
        for _, code in ORDER:
            for state in (1, 0):
                events.append((timestamp, 0, 1, code, state))
                events.append((timestamp, 1000, 0, 0, 0))
                timestamp += 1

        result = decode(transcript(events))

        self.assertTrue(result["first_scan_exact"])
        self.assertEqual(len(result["scans"]), 1)
        self.assertEqual(len(result["scans"][0]["events"]), 80)
        self.assertEqual(result["expected_order"], ORDER)

    def test_wrong_keycode_fails_exact_scan(self):
        events = []
        for key, code in ORDER:
            for state in (1, 0):
                observed_code = code + (1 if key == "1" else 0)
                events.extend(((0, 0, 1, observed_code, state),
                               (0, 1000, 0, 0, 0)))

        result = decode(transcript(events))

        self.assertFalse(result["first_scan_exact"])

    def test_missing_release_fails_exact_scan(self):
        events = []
        for _, code in ORDER:
            events.extend(((0, 0, 1, code, 1), (0, 1000, 0, 0, 0),
                           (1, 0, 1, code, 0), (1, 1000, 0, 0, 0)))
        events.pop(2)  # Remove the first key release event.

        result = decode(transcript(events))

        self.assertFalse(result["first_scan_exact"])

    def test_malformed_event_bytes_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "malformed event"):
            decode(HEADER + b"\n00 01\nlavos> ")

    def test_invalid_microseconds_are_rejected(self):
        event = struct.pack("<iiHHi", 1, 1_000_000, 1, ORDER[0][1], 1)
        row = " ".join(event.hex()[i:i + 2] for i in range(0, 32, 2))
        with self.assertRaisesRegex(ValueError, "invalid timeval"):
            decode(HEADER + b"\n" + row.encode("ascii") + b"\nlavos> ")

    def test_incomplete_capture_is_not_accepted(self):
        events = [(0, 0, 1, code, state) for _, code in ORDER
                  for state in (1, 0)]
        events.extend([(0, 1000, 0, 0, 0)] * len(events))
        data = transcript(events).removesuffix(b"lavos> ")

        result = decode(data)

        self.assertFalse(result["first_scan_exact"])
        self.assertFalse(result["scans"][0]["complete"])


if __name__ == "__main__":
    unittest.main()
