# LavOS — Stage 3B NOMMU Application ABI

Status: `IMPLEMENTED` (freestanding PIC bFLT `HOST_VALIDATED` + `EMULATOR_VALIDATED`; Buildroot uClibc-ng/elf2flt reproducible recipe prepared).

## Target Architecture

- **CPU**: ARM7EJ-S (ARMv5TEJ, no MMU, no core CP15 cache/MMU setup)
- **Compiler baseline**: `-march=armv5te -marm -msoft-float -Os`
- **Byte order**: Little-endian (`ELF32-LE` intermediate → `bFLT` v4 big-endian header)
- **Calling convention**: ARM EABI (AAPCS), soft-float (`-msoft-float`)
- **Executable format**: **bFLT v4** (`CONFIG_BINFMT_FLAT=y`, `bFLT` magic, 64-byte header)
- **Linking**: Static linking only (`BR2_STATIC_LIBS=y`), no dynamic loader (`ld.so`), no shared libraries
- **Relocations**: Either zero-relocation PIC (`flags = BFLT_FLAG_RAM (0x01)`) or `elf2flt`-emitted `GOTPIC` / absolute relocation table

## Supported Process Model (NOMMU)

- **`vfork()` + `execve()`**: Supported. Parent sleeps until child calls `_exit()` or `execve()`.
- **`fork()`**: **NOT supported** (no MMU page tables / copy-on-write). Userspace must use `vfork()`.
- **`mmap()`**: Only private anonymous allocations or read-only mappings on NOMMU-capable filesystems (e.g., ROMFS/RAMFS); writable shared file mappings are unavailable.
- **`brk()` / heap**: Replaced in uClibc-ng NOMMU by page-aligned `mmap(MAP_ANONYMOUS)` allocations.
- **Stack size**: Fixed at executable header creation (`stack_size` field in bFLT header); cannot grow dynamically on fault.
  - Minimal assembly probes (`serial_init`, `fs_probe`): `2,048` B verified.
  - C/uClibc-ng utilities: minimum `8,192` B recommended (`16,384` B for BusyBox `ash`).
- **Signals**: Supported by kernel `do_signal`; handlers execute in shared flat address space.
- **Memory fragmentation**: Large contiguous allocations can fail on 4 MiB PSRAM even when total free memory looks sufficient. Prefer bounded static buffers, streaming I/O, and `LavVM` for large datasets.

## Executable Audit Gate

Every bFLT binary deployed to LavOS must pass:
```fish
python3 tools/mt6261/audit_bflt.py <path-to-bflt-binary> --max-ram-bytes 524288 --min-stack-bytes 2048
```
Checks performed:
- `bFLT` magic & revision 4
- Segment ordering (`64 <= entry < data_start <= data_end <= bss_end`)
- Relocation table bounds (for uncompressed binaries)
- Minimum stack size and maximum estimated RAM footprint (`bss_end - 64 + stack_size`)
- Profile-specific NOMMU private mapping size, page-aligned size, and buddy allocation order (the default estimate excludes exec argv/env stack overhead)
- `RAM` / `GOTPIC` flag presence
- SHA-256 digest recorded in manifest

For a known exec argument/environment stack overhead, pass
`--exec-extra-stack-bytes N`. Without it, the NOMMU mapping is explicitly
reported as a minimum; the kernel adds argument strings, argv/envp pointers,
and alignment reserve during `exec`. The predicted buddy order describes the
contiguous request made by the loader and does not guarantee that the runtime
allocator can satisfy it.
