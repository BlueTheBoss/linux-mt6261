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

On reopen, CRC-checked complete records are retained. If the final append
ended in a short EOF tail, the helper truncates only those incomplete bytes
and reports `recovered_truncated_tail`; complete records with invalid CRCs or
indices remain fatal. This models recovery from an interrupted host-side
overlay append, not power-failure behavior of physical NOR.
If an append fails while the process remains alive, the helper rolls the
sidecar back to its prior record boundary before allowing another write. If
that rollback itself fails, the overlay object becomes unusable until closed
and reopened; this prevents a later record being appended after a torn one.
Failure-injection tests cover both paths.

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
fault and cannot persist back. This is a static XIP snapshot only; it is
separate from the synthetic SFI PIO fixture below. There is still no
guest-mapped SFI controller, BootROM, GFH loader or persistent cold-boot
emulation.

## SFI source-candidate fixture

`lavemu.bus.SfiMacPioFixture` is an isolated host-test fixture over
`VirtualNorImage`; it is not connected to `ArmCpu` or the guest MMIO bus. It
implements only a small single-line PIO command subset (JEDEC ID, status,
read, write-enable, page program, and sector erase). All mutations go to the
disposable COW image. Command completion is immediate, so the fixture does
not model controller timing, clocks, chip select, reset, FIFO backpressure,
interrupts, or physical electrical behavior.

The constructor requires a named status-bit candidate: `brom` uses ready bit 2
and busy bit 1, while `legacy-da` uses ready bit 1 and busy bit 0. These names
refer only to source-derived polling sequences. The BROM disassembly waits for
ready bit 2 and then for busy bit 1 to clear; pinned DA source polls ready bit 1
and busy bit 0. No default profile exists because hardware evidence has not
resolved the discrepancy. Tests exercise both synthetic contracts but do not
choose between them.

GPRAM is limited to a caller-visible 160-byte fixture by default, based on a
legacy source comment; this capacity has not been measured on hardware. Only
the implemented registers and widths are accepted. Unknown registers, QPI/SIO,
malformed commands, out-of-range transfers and writes without WREN fail
closed. Current tests use a synthetic `EF 70 16` ID and declared 4 MiB / 4 KiB
erase / 256-byte page geometry. These fixture inputs are not a new physical
device measurement.

The SFI fixture is host validated only. One short ARM instruction sequence
drives it through an explicitly constructed `MmioBus` and reads the synthetic
JEDEC ID back; this is not a Linux guest integration test. Guest XIP reads
remain a separate read-only snapshot and cannot observe these PIO mutations.
These tests do not validate the physical NOR controller, stock cold boot,
installation, or recovery.

## Host validation

From the repository root:

```sh
PYTHONPATH=emulator python3 -m unittest emulator.tests.test_nor -v
```

The thirteen helper tests cover base-image immutability, memory and persistent overlay
program/erase/discard, base identity, record corruption, zero-to-one rejection,
page and erase alignment, bounds, strict file validation, failed-constructor
cleanup, single-writer overlay locking, and recovery of an incomplete final
record while retaining earlier records. A complete CRC-corrupt record still
fails closed. Two failure-injection tests verify rollback of a caught partial
append, sticky failure when rollback cannot complete, and append-position I/O
failure without mutation. `test_sfi.py` covers both explicit
polling profiles and the narrow command subset, including the ARM-to-MMIO probe.
No physical storage or Linux guest execution is involved.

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

The XIP snapshot supports bounded execution from a supplied NOR window. The
isolated SFI source-candidate fixture does not yet connect to guest execution.
Guest-mapped SFI, GFH/cold-boot execution, interrupted update, and recovery
still require separate models and tests. Hardware must resolve the documented
BROM versus legacy-DA completion-bit discrepancy before a single physical
profile can be selected. Do not infer physical installability from these host
tests.
