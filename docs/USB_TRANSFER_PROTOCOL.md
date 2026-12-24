# LavOS binary transfer protocol draft

Status: host codec and host tests exist; no device receiver, file writer or
hardware transfer is implemented. This draft is designed to detect duplicate,
missing, truncated and corrupted traffic across the existing USB bulk serial
stream.

## Frame v1

All multibyte fields use network byte order. A frame is:

| Field | Size | Meaning |
|---|---:|---|
| Magic | 4 | ASCII `LXF1` |
| Version | 1 | `1` |
| Type | 1 | DATA=1, ACK=2, COMMIT=3, ERROR=4 |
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
writing its bytes a second time. A conflicting duplicate, gap, wrong session
or invalid CRC aborts the current transaction. This makes repeated USB data
detectable and idempotent at the application layer.

The future receiver should write to one bounded temporary file in RAM or on
SD, enforce a declared total file length and an overall digest, sync the file,
then expose it under its final name only after COMMIT validation. On timeout,
disconnect, checksum mismatch or interruption, remove the temporary file and
report an explicit error. An executable must not be invoked until length,
transfer digest and bFLT/ELF format checks pass. An ACK must name the session,
sequence and accepted byte count. A final response must include the total
length and digest.

No current userspace process implements these operations. The existing init
is a diagnostic command loop; its tty is in canonical mode and cannot yet
accept arbitrary binary payloads. A NOMMU toolchain / userspace execution path
and device-side raw TTY support are prerequisites. The codec is host-only and
does not establish usable transfer throughput or USB reliability.

## Host validation

Run the stdlib-only host tests from the repository root:

```sh
python3 tools/mt6261/test_lavos_xfer_protocol.py -v
```

The current eleven host tests pass. They include fragmented and concatenated
stream input, noise/corruption recovery, oversized length rejection, a
maximum-sized incomplete frame, a zero-session frame with a recomputed valid
CRC and sequence-space exhaustion.
This remains codec validation: there is no device receiver and no hardware
transfer result.
