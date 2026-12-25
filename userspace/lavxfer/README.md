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

This core is not a file receiver. It does not define file length, whole-file
digest, temporary-file lifecycle, ACK encoding, timeout, reconnect, path
validation, or executable verification. Those remain required before a target
file can be accepted or run. It has not been built with an ARM Linux NOMMU
toolchain or executed on LavOS. A separate freestanding ARMv4T probe compiles
this parser and executes its accept/duplicate path as actual guest ARM
instructions under LavEmu's current ARM926 Unicorn backend. That is a
component-emulator result; it does not verify ARM7EJ-S exception fidelity,
Linux process startup, libc behavior, or USB transport.

## Host checks

From the repository root:

```sh
make -C userspace/lavxfer check sanitize
```

Tests cover fragmented input, concatenated frames, corruption recovery,
session and sequence rejection, maximum payload, exact duplicate suppression,
sequence-space exhaustion, callback retry behavior, and a fixed wire vector
emitted by the existing Python codec. The emulator test runs one fixed-vector
DATA-plus-duplicate scenario from ARMv4T code. Neither result is target or USB
validation.
