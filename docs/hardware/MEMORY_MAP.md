# MT6261 memory map

Addresses below are physical/SoC bus addresses as used by the project unless
the row explicitly says alias or configured range. Capacity and usability are
kept distinct.

| Region | Base | Reported size/range | Evidence | Notes |
|---|---:|---:|---|---|
| PSRAM | `0x00000000` | 4 MiB physical | `LEGACY_IMPLEMENTATION`; sampled RAM read/write/restore was `HARDWARE_OBSERVED` | Bank-zero mapping depends on EMI remap. Active Linux config advertises `0x003FB000`, not all physical capacity. |
| Linux-configured RAM | `0x00000000` | `0x003FB000` bytes | `LEGACY_IMPLEMENTATION` | `configs/mt6261_minimal_defconfig`; top `0x5000` is outside Linux's configured span, but the exact reservation purpose is not asserted here. |
| low vectors / handoff | `0x00000000` | Linux vector page and boot data areas | `LEGACY_IMPLEMENTATION` and prior `HARDWARE_OBSERVED` handoff | Linux reserves its vectors; ATAG handoff used by verified boot. Exact reserved intervals are in boot docs/config. |
| Boot SYSRAM | `0x70000000` | through `0x7000AFFF` (44 KiB span) | `LEGACY_IMPLEMENTATION`; linker and probe evidence | `ram.ld` places stage around `0x70008800`. Legacy README also says 52 KB ceiling; unresolved discrepancy. |
| NOR XIP window | `0x10000000` | 4 MiB | `FIRMWARE_CONFIRMED` in legacy GFH/report; legacy hardware reports JEDEC `EF7016` | Do not infer a writable Linux partition from the XIP mapping. |
| SoC MMIO | `0xA0000000` family | sparse blocks | source-backed per block | Never map the full range as ordinary RAM. Unknown accesses must be explicit. |
| BootROM address space | `0xFFF00000` reported | ROM image 64 KiB in reference | firmware/legacy report | Exact runtime map and aliases remain mode-dependent. |

## LavEmu mapping rules

- Guest-visible RAM never exceeds 4 MiB; the configured Linux usable span is
  separately recorded in the machine config.
- SYSRAM is a separate region with bounds checks. A 52 KB claim must not
  silently expand the 44 KiB linker window.
- Guest NOR defaults to a read-only erased image (`0xff`); no guest flash
  command model exists. The separate host image helper supports disposable
  overlays and does not change guest MMIO behavior.
- The model reports the faulting guest address and access width. It does not
  turn unmapped addresses into extra RAM.
- Linux Image, boot stage, ATAGs, stack and scratch overlaps are validated
  before execution.

Sources: `configs/mt6261_minimal_defconfig`, pinned
`references/re-mt6261/firmware/boot/ram.ld`, `firmware/boot/flash.ld`,
`firmware/hal/mt6261.h`, legacy `docs/STOCK_RE.md`, and
`docs/BOOT_ARCHITECTURE.md`.
