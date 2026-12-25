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
guest NOR address range defaults to a read-only erased window. For XIP
experiments, `AddressSpace.mt6261()` can snapshot an exact-size regular-file
base image and optional already-existing, explicitly-geometrized COW overlay
into the guest's read-only XIP region. Snapshot loading rejects missing and
non-regular overlay paths instead of creating host files. Guest writes still
fault and cannot persist back. This
is a static XIP snapshot only; there is no SFI controller, BootROM, GFH loader
or persistent cold-boot emulation.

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

The XIP snapshot supports bounded execution from a supplied NOR window, but a
virtual SFI controller, GFH/cold-boot execution, interrupted update and
recovery still require separate models and tests. Before modeling SFI, resolve
the documented BROM versus legacy-DA completion-bit discrepancy in
`docs/HARDWARE_BRINGUP_LOG.md`. Do not infer physical installability from
these host tests.
