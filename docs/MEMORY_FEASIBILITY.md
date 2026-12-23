# Reference build and memory feasibility

Host-only AT91X40 ARM7TDMI, Linux v3.18.140, upstream commit
`6b1ae527b1fdee86e81da0cb26ced75731c6c0fa`. The tracked minimal configuration
uses NOMMU, ARM v4T, soft-float EABI, a 100 Hz tick, BFLT and an empty built-in
initramfs. It turns off MTD, block storage, networking, TTY and other optional
subsystems for size measurement. No phone kernel or userspace was built.

## Measurements

Reproduce with `make size-report JOBS=4`. The build used Arch GCC cross
16.2.0 and Binutils 2.47.20260726, native GCC 16.2.1 (20260810), GNU Make
4.4.1, Git 2.98.0, bc 1.08.2, gzip 1.15 and Python 3.14.10.

Two builds with fresh output directories and independently prepared sources
matched byte for byte for the configuration, both ELFs and both boot
images. A fresh project clone under a different absolute path also matched
all five files using the pinned upstream checkout and final patch series.
The default build directory rebuilt over the earlier output matched as well.
Expected SHA-256 digests for those host tools:

```text
26d0d8af95191ec902e95ef951299ffe288a04281ddafb0d10121c4be13b82c3  vmlinux
da3d29553a866356c71fe9ddd004ff699127c3c8de0009083130ac6edcd91c7a  Image
801a1b400a162c1588e0ffa8d25d96fbc71e6e9f7cd11af6fe8175f21188aa2b  zImage
```

An initial rebuild over old output picked up a stale Kbuild timestamp.
Patch 0003 handles this case. Compare fresh output directories when
checking reproducibility across host environments.

| Item | Bytes | Basis |
|---|---:|---|
| Text | 794,356 | GNU size, includes read-only data and other sections |
| Data | 67,412 | GNU size, includes writable initialized sections |
| BSS | 50,476 | GNU size aggregate, includes 49,796-byte .bss and a 680-byte NOBITS section |
| .text | 657,440 | ELF section |
| .rodata | 60,552 | ELF section |
| .init.text / .init.data | 43,272 / 11,988 | ELF sections |
| .vectors / .stubs | 32 / 684 | ELF sections at VMA 0 and 0x1000 |
| vmlinux | 1,211,524 | ELF file on disk, including symbols |
| Image | 866,432 | Uncompressed boot payload |
| zImage | 462,928 | Gzip payload plus decompressor |
| piggy.gzip | 446,626 | Compressed payload including the kernel build's size trailer |

The raw kernel entry is 0x01008000. The inherited AT91 platform boot Makefile
instead puts `zreladdr` at 0x20008000. This wrapper is an analysis artifact
with an address mismatch even for its AT91 configuration. The ELF also
contains a shared ARMv7-tagged decompressor with dormant CP15 paths. These
findings were measured from ELF and disassembly. Neither artifact was
executed. See [CPU compatibility](CPU_COMPATIBILITY.md).

## Peak early boot model

For a hypothetical port with matching link/load addresses and disjoint
placement, the reserved kernel span from `_text` to `_end` is 916,228 bytes,
including BSS and linker padding. The compressed object takes 462,960 bytes
through its BSS, plus the linked 4 KiB stack and 64 KiB heap reservation
(`arch/arm/boot/compressed/head.S:218–221,491–499,1298–1300` and
`vmlinux.lds.S:63–78` in that directory). Full staging is 532,592 bytes.
The disjoint sum is **1,448,820 bytes (1.38 MiB)**. It conservatively counts
kernel BSS and the entire decompressor heap at the same time. The actual
gzip decoder writes directly to the destination
(`arch/arm/boot/compressed/decompress.c:58–60`,
`lib/decompress_inflate.c:35–81`). This estimate assumes a single input copy
with no overlap relocation or additional boot image buffers.

Using the legacy reported 4 MiB physical PSRAM as a planning ceiling, a
32 KiB low reservation (which would include two pages for vectors/stubs and
boot parameters if the link offset allows), plus the legacy 20 KiB top
staging reservation, leaves about 2.57 MiB after the compressed early
boot model. Raw Image plus BSS and the same provisional reservations leaves
about 3.08 MiB before dynamic allocations. Neither figure includes
allocator and page metadata, kernel task stacks, diagnostic and transport
buffers, discrete DMA regions, modem/DSP regions, initramfs or init, or loss
from contiguous allocation constraints. If the loader needs a second complete
compressed staging copy, add approximately 452 KiB. SYSRAM's 10 KiB legacy
window cannot hold either image.

The size results justify a RAM-only raw Image experiment after the actual
PSRAM map, reserves and CPU boot ABI are confirmed. Runtime headroom through
allocator setup and first init remains unknown.
