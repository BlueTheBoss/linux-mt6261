# OPT-05 — Native Application XIP Research (`S3-21`)

Date: 2026-12-27  
Status: **`SOURCE_SUPPORTED`**.

## Findings from `fs/binfmt_flat.c` (Linux 3.18.140 NOMMU)
- Line `542`: `if ((flags & (FLAT_FLAG_RAM | FLAT_FLAG_GZIP)) == 0)` enters the kernel's **built-in XIP loading path**.
- For uncompressed non-`FLAT_FLAG_RAM` bFLT executables on CPU-addressable linear memory:
  - `.text` is executed **in place** via `do_mmap()` (zero RAM copy, shared across concurrent instances!).
  - Only writable `.data + .bss + stack` is allocated per instance.
- **Why SD cannot do direct XIP:** Ordinary SD cards behind the MSDC PIO controller (`0xA0130000`) are block-addressed, **not** CPU-addressable memory. True app XIP requires either:
  1. **Mapped SPI NOR** (`0x10000000` window — e.g., remaining `~438 KiB` below `0x1FC000` or freed space after Kernel XIP), OR
  2. **ROMFS `direct_mapping`** backed by a NOR MTD/linear address window.
- **Impact on BusyBox (`212 KiB` `order-6` RAM bFLT):** A GOTPIC build maps text from NOR and needs a measured 32 KiB private allocation block per instance. Three concurrent shell/applets therefore need about 96 KiB of these blocks instead of 768 KiB for three full order-6 RAM copies. An actual Linux LavEmu guest now passes two Hush `echo | grep` pipelines with the BusyBox payload and applets executing from the same NOR text address; broader workloads and physical memory savings remain pending.
