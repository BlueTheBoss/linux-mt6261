#!/usr/bin/env python3
"""Binary-safe LavOS transfer frame codec and duplicate-sequence guard."""

from dataclasses import dataclass
import struct
import zlib

MAGIC = b"LXF1"
VERSION = 1
MAX_PAYLOAD = 1024
HEADER = struct.Struct(">4sBBBBIIH")
TRAILER = struct.Struct(">I")
MAX_FRAME_SIZE = HEADER.size + MAX_PAYLOAD + TRAILER.size
FILE_METADATA = struct.Struct(">II")

DATA = 1
ACK = 2
COMMIT = 3
ERROR = 4
FRAME_TYPES = {DATA, ACK, COMMIT, ERROR}


def encode_file_metadata(total_length: int, whole_file_crc32: int) -> bytes:
    """Encode the eight-byte BEGIN/COMMIT metadata payload."""
    if not 0 <= total_length <= 0xFFFFFFFF:
        raise ValueError("file length out of range")
    if not 0 <= whole_file_crc32 <= 0xFFFFFFFF:
        raise ValueError("file checksum out of range")
    return FILE_METADATA.pack(total_length, whole_file_crc32)


def decode_file_metadata(payload: bytes):
    """Decode exactly the eight-byte BEGIN/COMMIT metadata payload."""
    if len(payload) != FILE_METADATA.size:
        raise ValueError("file metadata must be exactly eight bytes")
    return FILE_METADATA.unpack(payload)


@dataclass(frozen=True)
class Frame:
    kind: int
    session: int
    sequence: int
    payload: bytes
    flags: int = 0


def encode(frame: Frame) -> bytes:
    if frame.kind not in FRAME_TYPES:
        raise ValueError("unknown frame type")
    if not 0 <= frame.flags <= 0xFF:
        raise ValueError("flags out of range")
    if not 1 <= frame.session <= 0xFFFFFFFF:
        raise ValueError("session must be nonzero and in range")
    if not 0 <= frame.sequence <= 0xFFFFFFFF:
        raise ValueError("sequence out of range")
    if len(frame.payload) > MAX_PAYLOAD:
        raise ValueError("payload exceeds bounded frame size")
    header = HEADER.pack(MAGIC, VERSION, frame.kind, frame.flags, 0,
                         frame.session, frame.sequence, len(frame.payload))
    body = header + frame.payload
    return body + TRAILER.pack(zlib.crc32(body) & 0xFFFFFFFF)


def decode(data: bytes) -> Frame:
    if len(data) < HEADER.size + TRAILER.size:
        raise ValueError("truncated frame")
    magic, version, kind, flags, reserved, session, seq, length = \
        HEADER.unpack_from(data)
    if magic != MAGIC or version != VERSION:
        raise ValueError("bad frame signature or version")
    if kind not in FRAME_TYPES or reserved != 0 or flags != 0:
        raise ValueError("bad frame type or reserved field")
    if session == 0:
        raise ValueError("session must be nonzero")
    if length > MAX_PAYLOAD:
        raise ValueError("declared payload exceeds bound")
    expected_len = HEADER.size + length + TRAILER.size
    if len(data) != expected_len:
        raise ValueError("frame length mismatch")
    actual_crc, = TRAILER.unpack_from(data, HEADER.size + length)
    if actual_crc != zlib.crc32(data[:-TRAILER.size]) & 0xFFFFFFFF:
        raise ValueError("frame checksum mismatch")
    return Frame(kind, session, seq,
                 data[HEADER.size:HEADER.size + length], flags)


class SequenceGuard:
    """Accept contiguous DATA frames once; allow exact retransmission of last."""

    def __init__(self, session: int, first_sequence: int = 0):
        if not 1 <= session <= 0xFFFFFFFF:
            raise ValueError("session must be nonzero and in range")
        if not 0 <= first_sequence <= 0xFFFFFFFF:
            raise ValueError("sequence out of range")
        self.session = session
        self.expected = first_sequence
        self.last_payload = None

    def accept(self, frame: Frame) -> bool:
        """Return True for new data, False for exact duplicate of last frame."""
        if frame.kind != DATA or frame.session != self.session:
            raise ValueError("unexpected frame type or session")
        if not 0 <= frame.sequence <= 0xFFFFFFFF:
            raise ValueError("sequence out of range")
        if frame.sequence == self.expected:
            self.last_payload = frame.payload
            self.expected += 1
            return True
        if frame.sequence == self.expected - 1 and self.last_payload == frame.payload:
            return False
        raise ValueError("unexpected or conflicting sequence")


class FrameStreamDecoder:
    """Incrementally decode framed bytes from an unstructured byte stream.

    The retained input is bounded to one maximum-size frame. Invalid bytes and
    invalid candidate frames are skipped one byte at a time, allowing a later
    magic signature to recover framing without trusting USB packet boundaries.
    """

    def __init__(self):
        self._buffer = bytearray()
        self.discarded_bytes = 0

    @property
    def buffered_bytes(self):
        return len(self._buffer)

    def _drain(self, frames):
        while self._buffer:
            start = self._buffer.find(MAGIC)
            if start < 0:
                # Keep only a suffix that could begin a split magic signature.
                keep = 0
                for size in range(1, min(len(MAGIC) - 1, len(self._buffer)) + 1):
                    if self._buffer[-size:] == MAGIC[:size]:
                        keep = size
                drop = len(self._buffer) - keep
                if drop:
                    del self._buffer[:drop]
                    self.discarded_bytes += drop
                return
            if start:
                del self._buffer[:start]
                self.discarded_bytes += start
            if len(self._buffer) < HEADER.size:
                return
            fields = HEADER.unpack_from(self._buffer)
            length = fields[-1]
            if length > MAX_PAYLOAD:
                del self._buffer[0]
                self.discarded_bytes += 1
                continue
            frame_size = HEADER.size + length + TRAILER.size
            if len(self._buffer) < frame_size:
                return
            try:
                frame = decode(bytes(self._buffer[:frame_size]))
            except ValueError:
                del self._buffer[0]
                self.discarded_bytes += 1
                continue
            del self._buffer[:frame_size]
            frames.append(frame)

    def feed(self, data: bytes):
        """Return all complete frames found in *data*, retaining partial input."""
        frames = []
        view = memoryview(data)
        # Small chunks bound temporary decoder storage even if a caller passes
        # a large read buffer containing many frames or arbitrary noise.
        for offset in range(0, len(view), MAX_FRAME_SIZE):
            self._buffer.extend(view[offset:offset + MAX_FRAME_SIZE])
            self._drain(frames)
            if len(self._buffer) > MAX_FRAME_SIZE:
                raise AssertionError("stream decoder buffer bound exceeded")
        return frames
