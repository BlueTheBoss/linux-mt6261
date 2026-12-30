# Stock firmware analysis map

## Source and handling

The broad stock analysis is already maintained in the pinned
`references/re-mt6261` submodule at commit
`630d5e3652751ba615e855f7d25c2177e86890c7`. Its primary synthesis is
[`docs/reports/RESEARCH.md`](../../references/re-mt6261/docs/reports/RESEARCH.md);
the longer subsystem address/disassembly index is
[`docs/STOCK_RE.md`](../../references/re-mt6261/docs/STOCK_RE.md). The source
also contains the raw `dump.bin` and `brom.bin`. The legacy project warns
that the 4 MiB stock dump contains device-unique NVRAM. This project must not
copy, commit, or redistribute those images or private records.

The existing analysis is substantial, but its presence does not make every
statement a hardware fact. The reports label results such as disassembly
verified, string-supported, hardware-probed, inferred, and unknown. In
LavOS/LavEmu terms, disassembly can support `FIRMWARE_CONFIRMED`; it does not
become `HARDWARE_OBSERVED` unless a physical log or probe independently
confirms the behavior. The long reports include dated snapshots and explicit
corrections; read the correction sections before reusing older statements.

## Coverage and project crosswalk

| Analysis area | Existing primary material | LavOS/LavEmu crosswalk |
|---|---|---|
| Dump identity, flash/GFH, boot stages, XIP and image sections | `docs/reports/RESEARCH.md` §§0–3; `docs/STOCK_RE.md` §§1–3; `firmware/boot/` | [flash layout](FLASH_LAYOUT.md), [boot sequence](BOOT_SEQUENCE.md), Phase 09 tools |
| Address/literal pools, module tables and firmware function inventory | `docs/reports/RESEARCH.md` §3; `docs/STOCK_RE.md` §§3, 13–14 | [register map](REGISTER_MAP.md), Linux patch provenance, bounded `tools/firmware_literal_xrefs.py` |
| Pinmux, clocks, reset and peripheral sequencing | `docs/STOCK_RE.md` §§4–5; `firmware/hal/mt6261.h`, `main.c` and individual HAL files | per-peripheral source audits and isolated models; preserve unknown reset values |
| USB controller, endpoint transport, USB clocks/PHY | `firmware/hal/usb_serial.c`; `docs/STOCK_RE.md` §4.2; `docs/reports/RESEARCH.md` §6 | USB UDC/gadget implementation; current emulator only models a constrained scripted host path |
| MSDC/SD and DMA | `firmware/hal/sd.c`; `docs/reports/SD_RESEARCH.md`; `docs/STOCK_RE.md` §4.2 | [MSDC disassembly and physical CMD0/R2 findings](../MSDC_FINDINGS.md) |
| LCD, panel selection, keypad, indicators and GPIO | `firmware/hal/lcd.c`, `keypad.c`, `mt6261.h`; `docs/STOCK_RE.md` §§4–5 | [LCD audit](../LCD_EARLY_CONSOLE.md), [input audit](../PHASE07_INPUT_AUDIT.md); physical LCD rendering and all 20 individual keypad mappings have evidence, while exact pixel fidelity, clipping, and simultaneous-key rollover remain open |
| RTC, PMU, WDT, GPT and CIRQ | `firmware/hal/rtc.c`, `pmu.c`, `irq.c`; `docs/STOCK_RE.md` §4.3 | [register map](REGISTER_MAP.md), IRQ/timer model; avoid assuming reset state or clock frequency |
| NOR, FTL, NVRAM, backup and settings | `firmware/hal/nor.c`; `docs/STOCK_RE.md` §7; `docs/reports/RESEARCH.md` §7 | [flash layout](FLASH_LAYOUT.md), host-only auditor; no physical write authority |
| Audio, Bluetooth, camera/FM and GSM boundaries | `docs/reports/AUDIO_RESEARCH.md`, `GSM_RESEARCH.md`, and `RESEARCH.md` §§8–10; detailed FM/camera and BT/audio RE2 reports under `docs/reports/re2-artifacts/` | Evidence confirms stock firmware contains FM transport/driver routines in ALICE_2 and GC6133/GC6153 camera paths with sensor-ID logic; the primary image has no FM FSPI-base literal and physical camera identity remains unresolved. BT patch/protocol code exists, while prior hardware evidence still lacks ACK/RX. These prove firmware paths, not component population or working peripherals on the specific board. Do not mark FM, camera, or Bluetooth NOT_APPLICABLE from absent runtime support alone. GSM reports describe SoC/stock firmware capability and must not be treated as board RF-front-end evidence. |

The legacy notes point to external comparison projects and decompression
tools. Such references are cross-checks, not proof that another MT6261 board
has identical pin strapping, panel, register reset state, flash content, or
power sequence.

## Tools and reproducibility

Available in the current development environment: ARM GNU binutils
2.47.20260726, Capstone Python bindings 5.0.9 (engine API 5.0.7), and Unicorn
2.1.4. Ghidra, Rizin/radare2, QEMU system binaries, and Renode are not
installed. The legacy analysis used
objdump, Capstone, Python literal-pool/MMIO scans, strings, entropy and image
decompression checks; some later artifacts described under `/tmp` are
ephemeral and are not present in this checkout. The checked-in scanner accepts
one explicit code range, ARM/Thumb mode and file-offset/VA mapping; it reports
only PC-relative LDR literals in a configured candidate MMIO range. A result
does not prove that the loaded pointer is dereferenced. Its tests use synthetic
ARM and Thumb fixtures.

As a bounded cross-check, scanning 1,240 bytes at stock XIP VA
`0x1002D38C` (file offset `0x2D38C`) in Thumb mode found literal loads of
`0xA0450000` and `0xA0450F80`. The latter matches the documented LCD SIF command
address in the pinned legacy analysis. This is `FIRMWARE_CONFIRMED` evidence
for literal values in that selected function range, not hardware evidence or
proof that the loaded pointer is used as an MMIO transaction. No raw dump or
private data is copied into the result.

`tools/mt6261/gfh_scan.py` adds a bounded, metadata-only inventory pass for
regular firmware containers. On the pinned local stock dump it found four
structurally plausible `FILE_INFO` headers at file offsets `0x800`, `0x2800`,
`0xa000`, and `0xc33dc`. Their declared file ranges fit the 4 MiB container
and do not overlap. The last candidate has a jump offset before its payload,
so the scanner records it as a header candidate with an invalid entry offset;
it does not call it bootable. This confirms only the visible on-disk header
metadata. It does not authenticate signatures or establish how BL1/EXT
interprets any image. The firmware dump stays in the pinned private reference
and is not emitted as a scan artifact.

Recreate the metadata inventory without writing or extracting the dump:

```sh
python3 tools/mt6261/gfh_scan.py references/re-mt6261/dump.bin
```

Five synthetic tests cover declared range relationships, a signature crossing the
64 KiB read boundary, invalid entry metadata, non-regular input and the size
and candidate-count limits. Reported range containment is a relationship between declared file
extents, not proof of intentional nesting.

Recreate the check with:

```sh
python3 tools/firmware_literal_xrefs.py references/re-mt6261/dump.bin \
  --map-va 0x10000000 --map-offset 0 --code-va 0x1002d38c \
  --code-size 1240 --mode thumb --json
```

Recreate an analysis artifact only when a current LavOS question needs it,
record source offset and virtual address mapping, and avoid extracting private
NVRAM.

The machine-readable seed specification is structurally checked with
`python3 tools/validate_hardware_spec.py`. Its tests reject unapproved evidence
labels, overlapping physical regions, configured RAM outside physical RAM,
misaligned register addresses, and missing local source paths. This keeps the
ledger internally consistent; it does not validate hardware semantics.

## Findings that remain open

- SYSRAM report wording alternates between 44 KiB and 52 KB. The legacy RAM
  linker window `0x70000000..0x7000b000` is 44 KiB; physical capacity beyond
  that linker contract is not settled by the arithmetic.
- Exact SD clock source frequency and MSDC interrupt delivery remain unverified.
- LCD panel population/strap and complete initialization-to-pixel transfer
  path need reconciliation across firmware variants and physical hardware.
- Exact processor entry/exception state depends on boot path; ARM7EJ-S details
  cannot be inferred from an ARM926 backend merely because both implement
  ARMv5TEJ instructions.
- External cache, watchdog/power reset causes, and all peripheral reset values
  remain distinct questions. Do not turn source initialization values into
  reset-value claims.

## Primary external architecture references

- Arm, [ARM7EJ-S Technical Reference Manual DDI 0214](https://support.arm.com/documentation/ddi0214/b/introduction/arm7ej-s-processor-architecture?lang=en).
- Arm, [ARM926EJ-S Technical Reference Manual DDI 0198E](https://documentation-service.arm.com/static/5e8e3d1088295d1e18d3a9b2).
- QEMU, [Arm system emulation documentation](https://www.qemu.org/docs/master/system/target-arm.html). Broad CPU/board emulation support does not imply an MT6261 board model.

