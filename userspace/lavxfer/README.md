# LavOS bounded transfer receiver core

`lavxfer` is the portable C receive-side parser for the `LXF1` DATA frame
format in [`docs/USB_TRANSFER_PROTOCOL.md`](../../docs/USB_TRANSFER_PROTOCOL.md).
It consumes arbitrary byte-stream chunks, checks the signature, version,
reserved fields, payload bound, session, sequence and IEEE CRC32, and delivers
each accepted DATA payload through a caller callback. USB packet boundaries
have no meaning to this parser.

The receiver has no allocator or OS calls. Its two fixed byte arrays total
2,070 bytes: one 1,046-byte maximum wire frame and a 1,024-byte copy of the
last accepted payload for exact retransmission checks. Scalar fields and ABI
alignment add to the actual `sizeof(struct lavxfer_receiver)`.
It accepts one frame per call; concatenated frames remain buffered and can be
drained by calling again with an empty input. This makes work and callback
frequency explicit to a small userspace loop.

An exact retransmission of the immediately previous sequence returns
`LAVXFER_DUPLICATE` without calling the payload callback. A conflicting
duplicate, gap, wrong session or sequence wrap returns
`LAVXFER_SEQUENCE_ERROR`. Invalid candidate frames are skipped one byte at a
time so a later `LXF1` signature can resynchronize. `consumed` reports bytes
copied from the caller, allowing the caller to retain and retry the unconsumed
suffix. A callback error leaves the complete frame buffered; the callback must
make its own partial-write retry idempotent before the caller retries.

`file_txn.c` is a separate bounded transaction state machine. It keeps no file
contents in memory. A caller supplies `start`, all-or-error `append`, atomic
`commit`, and cleanup `abort` callbacks. The core enforces a caller-selected
maximum and declared length, incrementally checks the whole-file IEEE CRC32,
and exposes a final object only after an exact COMMIT length and checksum.
Callback failures abort the temporary object. The caller must make `append`
all-or-error: if its underlying writes partially modify the temporary file
before failing, `abort` must remove the entire temporary object. This is a
transaction core, not a filesystem adapter; it does not choose paths, sync
storage, handle disconnect timeouts, encode ACKs, or validate executable
formats. Its `lavxfer_file_txn_data()` callback validates session and
contiguous sequence before appending; it can be passed to the existing DATA
parser, but BEGIN/COMMIT frame dispatch is not integrated. The C suite covers
the state machine with an in-memory writer, not a real filesystem. No target
NOMMU toolchain or running LavOS integration is available. A separate
freestanding ARMv4T probe compiles the parser
and executes its accept/duplicate path as actual guest ARM instructions under
LavEmu's current ARM926 Unicorn backend. That is a component-emulator result;
it does not verify ARM7EJ-S exception fidelity, Linux process startup, libc
behavior, or USB transport.

## Host checks

From the repository root:

```sh
make -C userspace/lavxfer check sanitize arm-check
```

Tests cover fragmented input, concatenated frames, corruption recovery,
session and sequence rejection, maximum payload, exact duplicate suppression,
sequence-space exhaustion, callback retry behavior, and a fixed wire vector
emitted by the existing Python codec. Transaction tests cover exact binary
streaming, empty files, truncation, metadata/checksum mismatch, size overflow,
writer failures, and cleanup (10 C transaction tests). The Python codec has 12
tests including BEGIN/COMMIT metadata bounds. The emulator test runs one
fixed-vector DATA-plus-duplicate scenario from ARMv4T code. Neither result is
target or USB validation.
