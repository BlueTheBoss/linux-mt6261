#!/usr/bin/env python3
"""Host tests for the bounded binary transfer frame codec."""

import unittest
import struct
import zlib

from lavos_xfer_protocol import (ACK, BEGIN, COMMIT, DATA, ERROR, MAX_FRAME_SIZE, Frame,
                                 FrameStreamDecoder, SequenceGuard, decode,
                                 decode_ack, decode_error, decode_file_metadata,
                                 encode, encode_ack, encode_error,
                                 encode_file_metadata)


class TransferProtocolTests(unittest.TestCase):
    def test_file_transaction_metadata_round_trip_and_bounds(self):
        metadata = encode_file_metadata(0x12345678, 0x90abcdef)
        self.assertEqual(metadata, bytes.fromhex("1234567890abcdef"))
        self.assertEqual(decode_file_metadata(metadata),
                         (0x12345678, 0x90abcdef))
        self.assertEqual(decode_file_metadata(encode_file_metadata(0, 0)),
                         (0, 0))
        with self.assertRaisesRegex(ValueError, "exactly eight"):
            decode_file_metadata(metadata[:-1])
        with self.assertRaisesRegex(ValueError, "length out of range"):
            encode_file_metadata(0x100000000, 0)
        with self.assertRaisesRegex(ValueError, "checksum out of range"):
            encode_file_metadata(0, -1)

    def test_control_frame_types_and_zero_sequence_metadata(self):
        metadata = encode_file_metadata(1234, 0x89abcdef)
        for kind in (BEGIN, COMMIT):
            frame = Frame(kind, 0x10203040, 0, metadata)
            decoded = decode(encode(frame))
            self.assertEqual(decoded, frame)
            self.assertEqual(decode_file_metadata(decoded.payload),
                             (1234, 0x89abcdef))
        self.assertEqual((DATA, BEGIN, ACK, COMMIT, ERROR), (1, 2, 3, 4, 5))

    def test_ack_and_error_payloads_have_stable_wire_vectors(self):
        ack = encode_ack(0x12345678, 7, DATA, 3)
        error = encode_error(0x12345678, 7, DATA, 6)
        self.assertEqual(ack.hex(),
                         "4c5846310103000012345678000000070003010003099cfa4f")
        self.assertEqual(error.hex(),
                         "4c58463101050000123456780000000700020106ef870fd9")
        self.assertEqual(decode_ack(decode(ack)), (DATA, 3))
        self.assertEqual(decode_error(decode(error)), (DATA, 6))
        with self.assertRaisesRegex(ValueError, "ACK must identify"):
            encode_ack(1, 0, ACK, 0)
        with self.assertRaisesRegex(ValueError, "unknown error code"):
            encode_error(1, 0, DATA, 0)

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

    def test_decoder_rejects_zero_session(self):
        wire = bytearray(encode(Frame(DATA, 1, 0, b"x")))
        struct.pack_into(">I", wire, 8, 0)
        struct.pack_into(">I", wire, len(wire) - 4,
                         zlib.crc32(wire[:-4]) & 0xffffffff)
        with self.assertRaisesRegex(ValueError, "session must be nonzero"):
            decode(bytes(wire))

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

    def test_sequence_space_exhaustion_does_not_wrap(self):
        guard = SequenceGuard(12, 0xffffffff)
        last = Frame(DATA, 12, 0xffffffff, b"last")
        self.assertTrue(guard.accept(last))
        self.assertFalse(guard.accept(last))
        with self.assertRaisesRegex(ValueError, "unexpected"):
            guard.accept(Frame(DATA, 12, 0, b"wrapped"))

    def test_stream_decoder_handles_fragmentation_and_concatenation(self):
        expected = [Frame(DATA, 13, 0, b"first\x00"),
                    Frame(DATA, 13, 1, bytes(range(128)))]
        stream = b"".join(encode(frame) for frame in expected)
        decoder = FrameStreamDecoder()
        actual = []
        for byte in stream:
            actual.extend(decoder.feed(bytes((byte,))))
        self.assertEqual(actual, expected)
        self.assertEqual(decoder.buffered_bytes, 0)

    def test_stream_decoder_discards_noise_and_recovers_after_corruption(self):
        good = encode(Frame(DATA, 14, 0, b"valid"))
        corrupt = bytearray(encode(Frame(DATA, 14, 0, b"broken")))
        corrupt[-1] ^= 0x80
        decoder = FrameStreamDecoder()
        self.assertEqual(decoder.feed(b"noise" + bytes(corrupt) + good),
                         [Frame(DATA, 14, 0, b"valid")])
        self.assertGreater(decoder.discarded_bytes, 0)
        self.assertEqual(decoder.buffered_bytes, 0)

    def test_stream_decoder_rejects_oversized_candidate_and_keeps_bounded(self):
        oversized_header = bytearray(18)
        oversized_header[:4] = b"LXF1"
        struct.pack_into(">H", oversized_header, 16, 0xffff)
        good = encode(Frame(DATA, 15, 0, b"after invalid header"))
        decoder = FrameStreamDecoder()
        self.assertEqual(decoder.feed(bytes(oversized_header) + good),
                         [Frame(DATA, 15, 0, b"after invalid header")])
        self.assertLessEqual(decoder.buffered_bytes, MAX_FRAME_SIZE)

    def test_stream_decoder_retains_at_most_one_incomplete_maximum_frame(self):
        expected = Frame(DATA, 16, 0, bytes(range(256)) * 4)
        wire = encode(expected)
        self.assertEqual(len(wire), MAX_FRAME_SIZE)
        decoder = FrameStreamDecoder()
        self.assertEqual(decoder.feed(wire[:-1]), [])
        self.assertEqual(decoder.buffered_bytes, MAX_FRAME_SIZE - 1)
        self.assertEqual(decoder.feed(wire[-1:]), [expected])
        self.assertEqual(decoder.buffered_bytes, 0)


if __name__ == "__main__":
    unittest.main()
