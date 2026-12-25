# LavOS binary transfer protocol draft

Status: Python codec, portable C stream dispatcher, in-memory transaction
writer, and host POSIX writer have component tests. There is no target file
writer integration or hardware transfer result. This draft is designed to detect duplicate,
missing, truncated and corrupted traffic across the existing USB bulk serial
stream.

## Frame v1

All multibyte fields use network byte order. A frame is:

| Field | Size | Meaning |
|---|---:|---|
| Magic | 4 | ASCII `LXF1` |
| Version | 1 | `1` |
| Type | 1 | DATA=1, BEGIN=2, ACK=3, COMMIT=4, ERROR=5 |
| Flags | 1 | Reserved for future use; v1 sender sets zero |
| Reserved | 1 | Must be zero |
| Session | 4 | Host-selected nonzero transfer identifier |
| Sequence | 4 | Per-session monotonically increasing DATA number |
| Payload length | 2 | Exact byte length, at most 1024 |
| Payload | 0–1024 | Binary data; zero bytes are valid |
| CRC32 | 4 | IEEE CRC32 over the complete header and payload |

The USB packet boundary is not a protocol frame boundary. Receivers must
accumulate exactly the declared length and must reject incomplete frames,
oversized lengths, bad signatures, nonzero reserved bytes and CRC mismatch.
The host codec is `tools/mt6261/lavos_xfer_protocol.py`; its tests cover binary
round-trip, truncation, corruption, bounds and duplicate sequence handling.
Session identifiers must be nonzero. Sequence numbers are unsigned 32-bit
values and do not wrap within a session; after sequence `0xffffffff`, the
sender must begin a new session rather than send sequence zero. The codec
rejects sequence gaps and conflicting retransmissions.
`FrameStreamDecoder` accepts arbitrary input chunking, emits concatenated
frames, discards noise and corrupt candidates, and retains at most one
maximum-sized incomplete frame. CRC and semantic validation still apply after
resynchronization.

## Sequence and file transaction

The receiver accepts only the expected sequence. An exact retransmission of
the immediately previous DATA sequence and payload may be ACKed again without
writing its bytes a second time. Exact BEGIN metadata may be repeated without
restarting the temporary writer, and exact COMMIT metadata may be repeated
without republishing the file. These control retries are idempotent within the
current in-memory transfer state. A conflicting BEGIN, conflicting duplicate,
gap, wrong session or invalid CRC aborts the current transaction. This makes
repeated USB data detectable and idempotent at the application layer.

The future receiver should write to one bounded temporary file in RAM or on
SD, enforce a declared total file length and an overall digest, sync the file,
then expose it under its final name only after COMMIT validation. On timeout,
disconnect, checksum mismatch or interruption, remove the temporary file and
report an explicit error. An executable must not be invoked until length,
transfer digest and bFLT/ELF format checks pass. An ACK must name the session,
sequence and accepted byte count. A final response must include the total
length and digest.

The initial v1 transaction metadata payload is exactly eight bytes: unsigned
32-bit total file length followed by the IEEE CRC32 of the complete file,
both in network byte order. `BEGIN` and `COMMIT` repeat these same values;
their frame sequence field is zero. DATA sequence numbers start at zero and
must be contiguous. A receiver applies its configured maximum before creating
the temporary file. Empty files are valid and have CRC32 zero. CRC32 detects
accidental corruption and is not an authenticity mechanism. ACK payloads are
exactly three bytes: accepted frame type (BEGIN=2, DATA=1, or COMMIT=4),
followed by accepted payload length as unsigned BE16. The ACK header repeats
the accepted frame session and sequence. ERROR payloads are exactly two bytes:
rejected frame type followed by an error code. Codes are 1 malformed,
2 unsupported, 3 limit, 4 storage, 5 checksum, 6 sequence, and 7 timeout.
ERROR headers repeat the offending frame session and sequence. Python and C
encoders share golden vectors. Retry timing, transport delivery and a target
response loop are not implemented.

The host codec can now stream a seekable file in two bounded passes: it emits
BEGIN metadata, DATA frames of at most 1,024 bytes, and COMMIT only after the
second pass matches the first pass length and CRC. A source change causes an
exception before COMMIT is emitted. This is frame construction, not transport
delivery. `AckTracker` holds exact outstanding frame bytes for retry, validates
ACK session/type/sequence/length, suppresses exact duplicate ACKs and reports a
matching ERROR. No current userspace process implements the
receiver. The existing init is a diagnostic command loop; its tty is in
canonical mode and cannot yet accept arbitrary binary payloads. A NOMMU
toolchain / userspace execution path and device-side raw TTY support remain
prerequisites. The host sender does not establish USB reliability.

## Host validation

Run the stdlib-only host tests from the repository root:

```sh
python3 tools/mt6261/test_lavos_xfer_protocol.py -v
```

The current nineteen host tests pass. They include fragmented and concatenated
stream input, noise/corruption recovery, oversized length rejection, a
maximum-sized incomplete frame, a zero-session frame with a recomputed valid
CRC, sequence-space exhaustion, ACK/ERROR vectors, stream-sender bounds,
empty-file and source-change behavior, exact response retries, duplicate ACKs,
and remote ERROR matching.
This remains codec validation: there is no device receiver and no hardware
transfer result.

The portable C receive core is in `userspace/lavxfer/`. Its generic stream
parser validates the common header, bounded lengths and frame CRC, while
preserving exact duplicate suppression and contiguous sequence checks for
DATA. `transfer.c` routes BEGIN/DATA/COMMIT through the transaction state
machine: BEGIN binds one nonzero session and declares a bounded file, DATA is
appended once in sequence, and COMMIT publishes only after length and whole-
file CRC validation. Exact BEGIN/COMMIT retries are accepted idempotently; a
second BEGIN with different metadata, unexpected ACK/ERROR, sequence gap,
session mismatch, writer failure or invalid commit fails the transfer; callers
can explicitly abort on disconnect or timeout. Permanent semantic rejection
consumes its frame so the byte stream does not remain stuck on it. Temporary
callback failures retain the complete frame for caller-directed retry. The
stream parser does not automatically emit ACK or ERROR responses; standalone C
encoders exist, and corrupt-frame resynchronization does not enforce a
transaction timeout.

Run C, sanitizer and ARM object checks with `make -C userspace/lavxfer
check sanitize arm-check`. C tests exercise a fragmented complete BEGIN/DATA/COMMIT stream,
duplicate suppression, empty files, sequence-gap abort, malformed BEGIN
rejection, unexpected ACK rejection, caller abort, and fixed ACK/ERROR wire
vectors. A freestanding ARMv4T
LavEmu probe executes the same wire path, duplicate suppression, binary
verification, CRC commit, bad-checksum abort and ACK/ERROR golden vectors.
Python tests cover the assigned control-frame types and response payload
vectors. The probe runs on LavEmu's ARM926 Unicorn
backend and does not validate target Linux or physical USB. The dispatcher is
not connected to a raw TTY, target initramfs, response queue or executable
validator. No target NOMMU or USB file-transfer result is established. See the
component README for the callback contract. A separate POSIX adapter is
host-tested with temporary directories for safe path handling, binary file
publication and no-overwrite behavior; it is not target integration.
