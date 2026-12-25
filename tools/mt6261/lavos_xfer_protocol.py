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
ACK_PAYLOAD = struct.Struct(">BH")
ERROR_PAYLOAD = struct.Struct(">BB")

DATA = 1
BEGIN = 2
ACK = 3
COMMIT = 4
ERROR = 5
FRAME_TYPES = {DATA, BEGIN, ACK, COMMIT, ERROR}
ACKABLE_TYPES = {DATA, BEGIN, COMMIT}
ERROR_CODES = {
    "malformed": 1,
    "unsupported": 2,
    "limit": 3,
    "storage": 4,
    "checksum": 5,
    "sequence": 6,
    "timeout": 7,
}


class RemoteTransferError(RuntimeError):
    """A matching device ERROR response for the pending frame."""

    def __init__(self, frame_type: int, sequence: int, error_code: int):
        self.frame_type = frame_type
        self.sequence = sequence
        self.error_code = error_code
        super().__init__("remote rejected frame type %d sequence %d (error %d)" %
                         (frame_type, sequence, error_code))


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


def encode_ack(session: int, sequence: int, frame_type: int,
               accepted_length: int) -> bytes:
    """Encode an ACK naming the accepted frame type and payload length."""
    if frame_type not in ACKABLE_TYPES:
        raise ValueError("ACK must identify BEGIN, DATA, or COMMIT")
    if not 0 <= accepted_length <= MAX_PAYLOAD:
        raise ValueError("accepted payload length out of range")
    return encode(Frame(ACK, session, sequence,
                        ACK_PAYLOAD.pack(frame_type, accepted_length)))


def decode_ack(frame: "Frame") -> tuple[int, int]:
    if frame.kind != ACK or len(frame.payload) != ACK_PAYLOAD.size:
        raise ValueError("invalid ACK frame")
    frame_type, accepted_length = ACK_PAYLOAD.unpack(frame.payload)
    if frame_type not in ACKABLE_TYPES or accepted_length > MAX_PAYLOAD:
        raise ValueError("invalid ACK fields")
    return frame_type, accepted_length


def encode_error(session: int, sequence: int, frame_type: int,
                 error_code: int) -> bytes:
    """Encode an ERROR naming the rejected frame and stable error code."""
    if frame_type not in FRAME_TYPES:
        raise ValueError("unknown rejected frame type")
    if not 1 <= error_code <= max(ERROR_CODES.values()):
        raise ValueError("unknown error code")
    return encode(Frame(ERROR, session, sequence,
                        ERROR_PAYLOAD.pack(frame_type, error_code)))


def decode_error(frame: "Frame") -> tuple[int, int]:
    if frame.kind != ERROR or len(frame.payload) != ERROR_PAYLOAD.size:
        raise ValueError("invalid ERROR frame")
    frame_type, error_code = ERROR_PAYLOAD.unpack(frame.payload)
    if frame_type not in FRAME_TYPES or error_code not in ERROR_CODES.values():
        raise ValueError("invalid ERROR fields")
    return frame_type, error_code


def iter_file_frames(source, session: int, chunk_size: int = MAX_PAYLOAD):
    """Yield bounded BEGIN/DATA/COMMIT frames from a stable seekable stream.

    The source is scanned once to calculate transaction metadata and again to
    emit DATA. The second pass is checked before COMMIT is emitted. If contents
    or length changed, an OSError is raised and the receiver must discard the
    incomplete transaction. At most one data chunk is retained at a time.
    """
    if not 1 <= chunk_size <= MAX_PAYLOAD:
        raise ValueError("chunk size out of range")
    try:
        origin = source.tell()
        source.seek(origin)
    except (AttributeError, OSError) as exc:
        raise ValueError("source must be seekable") from exc

    total = 0
    whole_crc = 0
    while True:
        chunk = source.read(chunk_size)
        if chunk == b"":
            break
        if not isinstance(chunk, (bytes, bytearray, memoryview)):
            raise ValueError("source read must return bytes")
        if len(chunk) > chunk_size:
            raise ValueError("source returned more bytes than requested")
        total += len(chunk)
        if total > 0xFFFFFFFF:
            raise ValueError("file exceeds v1 length limit")
        whole_crc = zlib.crc32(chunk, whole_crc)
    whole_crc &= 0xFFFFFFFF

    try:
        source.seek(origin)
    except OSError as exc:
        raise ValueError("source must be seekable") from exc
    metadata = encode_file_metadata(total, whole_crc)
    yield encode(Frame(BEGIN, session, 0, metadata))

    sent = 0
    sent_crc = 0
    sequence = 0
    while True:
        chunk = source.read(chunk_size)
        if chunk == b"":
            break
        if not isinstance(chunk, (bytes, bytearray, memoryview)) or len(chunk) > chunk_size:
            raise OSError("source returned invalid data during transfer")
        sent += len(chunk)
        sent_crc = zlib.crc32(chunk, sent_crc)
        yield encode(Frame(DATA, session, sequence, bytes(chunk)))
        sequence += 1
    if sent != total or (sent_crc & 0xFFFFFFFF) != whole_crc:
        raise OSError("source changed between metadata and data passes")
    yield encode(Frame(COMMIT, session, 0, metadata))


class AckTracker:
    """Match one outstanding frame to ACK/ERROR responses and expose retries."""

    def __init__(self, session: int):
        if not 1 <= session <= 0xFFFFFFFF:
            raise ValueError("session must be nonzero and in range")
        self.session = session
        self.pending = None
        self.last_ack = None

    def expect(self, wire: bytes) -> None:
        outgoing = decode(wire)
        if outgoing.kind not in ACKABLE_TYPES or outgoing.session != self.session:
            raise ValueError("outgoing frame is not an ACKable frame in this session")
        identity = (outgoing.kind, outgoing.session, outgoing.sequence,
                    len(outgoing.payload))
        if self.pending is not None:
            if self.pending == (identity, bytes(wire)):
                return  # Caller is retrying the exact same frame.
            raise ValueError("another frame is awaiting acknowledgement")
        self.pending = (identity, bytes(wire))

    @property
    def retry_wire(self):
        """The exact outstanding bytes, or None when no ACK is pending."""
        return None if self.pending is None else self.pending[1]

    def accept(self, wire: bytes) -> bool:
        """Consume response; return False only for an exact duplicate ACK."""
        response = decode(wire)
        if response.session != self.session:
            raise ValueError("response session mismatch")
        if response.kind == ACK:
            frame_type, accepted_length = decode_ack(response)
            identity = (frame_type, response.session, response.sequence,
                        accepted_length)
            if self.pending is not None and self.pending[0] == identity:
                self.pending = None
                self.last_ack = identity
                return True
            if identity == self.last_ack:
                return False
            raise ValueError("ACK does not match pending frame")
        if response.kind == ERROR:
            frame_type, error_code = decode_error(response)
            identity = (frame_type, response.session, response.sequence)
            if (self.pending is None or
                    self.pending[0][:3] != identity):
                raise ValueError("ERROR does not match pending frame")
            self.pending = None
            raise RemoteTransferError(frame_type, response.sequence, error_code)
        raise ValueError("response is not ACK or ERROR")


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
