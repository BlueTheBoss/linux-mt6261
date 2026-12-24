#!/usr/bin/env python3
"""Host tests for the bounded binary transfer frame codec."""

import unittest

from lavos_xfer_protocol import ACK, DATA, Frame, SequenceGuard, decode, encode


class TransferProtocolTests(unittest.TestCase):
    def test_binary_round_trip(self):
        payload = bytes(range(256)) + b"\x00\xff\r\n"
        frame = Frame(DATA, 0x12345678, 7, payload)
        self.assertEqual(decode(encode(frame)), frame)

    def test_short_and_corrupt_frames_are_rejected(self):
        good = encode(Frame(ACK, 3, 4, b"ack"))
        with self.assertRaisesRegex(ValueError, "truncated"):
            decode(good[:10])
        with self.assertRaisesRegex(ValueError, "length mismatch"):
            decode(good[:-1])
        broken = bytearray(good)
        broken[-2] ^= 1
        with self.assertRaisesRegex(ValueError, "checksum"):
            decode(bytes(broken))

    def test_payload_bound_is_enforced(self):
        with self.assertRaisesRegex(ValueError, "bounded"):
            encode(Frame(DATA, 1, 0, bytes(1025)))
        with self.assertRaisesRegex(ValueError, "nonzero"):
            encode(Frame(DATA, 0, 0, b"x"))

    def test_exact_duplicate_does_not_advance_twice(self):
        guard = SequenceGuard(9)
        data = Frame(DATA, 9, 0, b"\x00payload\xff")
        self.assertTrue(guard.accept(data))
        self.assertFalse(guard.accept(data))
        self.assertEqual(guard.expected, 1)
        self.assertTrue(guard.accept(Frame(DATA, 9, 1, b"next")))

    def test_conflicting_duplicate_and_gap_fail(self):
        guard = SequenceGuard(11)
        self.assertTrue(guard.accept(Frame(DATA, 11, 0, b"first")))
        with self.assertRaisesRegex(ValueError, "conflicting"):
            guard.accept(Frame(DATA, 11, 0, b"other"))
        with self.assertRaisesRegex(ValueError, "unexpected"):
            guard.accept(Frame(DATA, 11, 2, b"gap"))


if __name__ == "__main__":
    unittest.main()
