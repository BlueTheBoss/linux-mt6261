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
before failing, `abort` must remove the entire temporary object. `transfer.c`
binds one session on BEGIN, dispatches DATA through the parser and transaction,
validates COMMIT, consumes permanent semantic rejections, and exposes explicit
abort for disconnect or timeout. Identical BEGIN and COMMIT retries are
idempotent within the current receiver state, so a lost control acknowledgement
does not restart the writer or publish the file twice. Fixed ACK and ERROR
frame encoders are provided, but the dispatcher does not enqueue responses or
implement a transport timeout policy.
`posix_writer.c` is a separate host/POSIX adapter. It receives an already-open
directory FD and one basename, creates an exclusive temporary file with mode
0600, syncs streamed contents and publishes via no-replace `linkat`. Its tests
use temporary host directories. This adapter has not been cross-built against
the target libc and is not connected to the raw TTY receiver. The Python host
codec also has a two-pass bounded file-frame generator that checks the source
length and CRC again before emitting COMMIT. The C suite covers the in-memory
writer and complete frame dispatcher. No target NOMMU
toolchain or running LavOS integration is available. A freestanding ARMv4T
probe compiles the parser, transaction core, dispatcher and response encoders
and executes BEGIN, DATA, duplicate suppression, binary-content verification,
COMMIT, bad-checksum abort, and ACK/ERROR golden vectors as actual guest ARM
instructions under LavEmu’s current
ARM926 Unicorn backend. That is a component-emulator result; it does not verify
ARM7EJ-S exception fidelity, Linux process startup, libc behavior, or USB
transport.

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
writer failures, and cleanup (11 C transaction tests); POSIX tests check atomic
no-overwrite publication, cleanup and path rejection (3 tests). Six C dispatcher tests cover complete wire transaction, fragmented input,
duplicate data, exact BEGIN/COMMIT retries, invalid control frames, sequence
gaps, empty files, explicit abort, and ACK/ERROR golden vectors. The Python
codec has 19 tests including BEGIN/COMMIT frame types, metadata bounds,
response vectors, streaming/source-change checks, exact retry bytes, duplicate
ACK suppression and ERROR matching. The emulator test compiles the parser, transaction core and dispatcher as
freestanding ARMv4T code and executes BEGIN/DATA/COMMIT, duplicate suppression,
binary-content check, valid CRC commit, and abort on an incorrect final
checksum under LavEmu’s ARM926 Unicorn backend. This is a component result, not
ARM7EJ-S, Linux NOMMU, target USB or physical validation.
