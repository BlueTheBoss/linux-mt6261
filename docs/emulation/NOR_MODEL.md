# LavEmu disposable NOR image helper

Status: `HOST_VALIDATED` host-side copy-on-write image helper only. This is
not an MT6261 NOR controller, BootROM, GFH loader, guest boot path, or physical
flash interface.

## Behavior

`VirtualNorImage` reads a caller-supplied regular file through a read-only file
descriptor and keeps mutations in an overlay keyed by erase block. Without an
overlay path it is process-local RAM. With an explicit overlay path, it stores
append-only full-block records in a separate regular file, checks each record
with CRC32, and binds the overlay header to the base image SHA-256 and declared
geometry. `discard()` resets that sidecar to its header. A non-blocking
exclusive advisory lock prevents two emulator processes from appending
competing views of one persistent overlay. Constructor failure closes opened
descriptors. There is no operation that writes the base image.

The caller must provide exact image size, erase-block size, and program-page
size. The helper rejects inconsistent geometry, non-regular or wrong-sized
base images, out-of-range operations, unaligned erases, and program requests
that cross a page boundary. Program operations enforce the generic NOR
one-to-zero bit transition rule. These are explicit fixture rules; the
defaults do not claim the physical EF7016 geometry or exact MT6261 flash
behavior.

The sidecar is a disposable host file, not a flash writer. This helper does not
define device addresses or partitions. `flash_layout_audit.py`
continues to validate a separately supplied, evidence-backed manifest. The
emulator's guest NOR address range remains a read-only erased window until a
separately reviewed controller and boot path exist.

## Host validation

From the repository root:

```sh
PYTHONPATH=emulator python3 -m unittest emulator.tests.test_nor -v
```

The eight tests cover base-image immutability, memory and persistent overlay
program/erase/discard, base identity, record corruption, zero-to-one rejection,
page and erase alignment, bounds, strict file validation, failed-constructor
cleanup, and single-writer overlay locking. No physical storage or guest
execution is involved.

The host-only virtual installer uses a manifest validated by
`flash_layout_audit.py` and defaults to plan-only. Applying a placement
requires `--apply-virtual`, an empty COW overlay and erased destination bytes;
the tool writes and verifies only the overlay. Its synthetic-file tests run
with:

```sh
python3 tools/mt6261/test_virtual_nor_install.py -v
```

The installer does not authenticate GFH signatures, validate bootloader
acceptance, create a physical install plan, or access a USB target.

## Next work

The host fixture supports installation checks, but a virtual NOR controller,
GFH/cold-boot execution, interrupted update and recovery still require separate
models and tests. Do not infer physical installability from these host tests.
