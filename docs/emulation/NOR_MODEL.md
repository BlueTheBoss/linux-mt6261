# LavEmu disposable NOR image helper

Status: `HOST_VALIDATED` host-side copy-on-write image helper only. This is
not an MT6261 NOR controller, BootROM, GFH loader, guest boot path, or physical
flash interface.

## Behavior

`VirtualNorImage` reads a caller-supplied regular file through a read-only file
descriptor and keeps mutations in a process-local RAM overlay keyed by erase
block. `discard()` drops all overlay blocks; closing also drops them. There is
no operation that writes the base image.

The caller must provide exact image size, erase-block size, and program-page
size. The helper rejects inconsistent geometry, non-regular or wrong-sized
base images, out-of-range operations, unaligned erases, and program requests
that cross a page boundary. Program operations enforce the generic NOR
one-to-zero bit transition rule. These are explicit fixture rules; the
defaults do not claim the physical EF7016 geometry or exact MT6261 flash
behavior.

This helper does not define device addresses or partitions. `flash_layout_audit.py`
continues to validate a separately supplied, evidence-backed manifest. The
emulator's guest NOR address range remains a read-only erased window until a
separately reviewed controller and boot path exist.

## Host validation

From the repository root:

```sh
PYTHONPATH=emulator python3 -m unittest emulator.tests.test_nor -v
```

The four tests cover base-image immutability, overlay program/erase/discard,
zero-to-one rejection, page and erase alignment, bounds, and strict base-file
validation. No physical storage or guest execution is involved.

## Next work

Use disposable images to test a future virtual NOR controller and installer.
Keep flash layout, image containers, cold boot, interrupted updates, and
recovery separate from this image helper. Do not infer physical installability
from these host tests.
