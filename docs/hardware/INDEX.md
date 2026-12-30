# MT6261 hardware knowledge base

This is the source-oriented hardware index for LavOS and LavEmu. Hardware
claims carry an evidence level and board scope; no address or behavior becomes
hardware-verified merely because it is present in code.

## Evidence labels

- `HARDWARE_OBSERVED`: captured from a physical run with an identified test
  and retained output.
- `FIRMWARE_CONFIRMED`: verified in a bounded disassembly/source path of the
  pinned stock firmware or BootROM.
- `DOCUMENTATION_CONFIRMED`: supported by an identified primary technical
  document.
- `LEGACY_IMPLEMENTATION`: present in the pinned BareOS source; runtime
  behavior may still be unverified.
- `CROSS_REFERENCE`: supported by a related implementation or chipset, not
  assumed identical to this variant.
- `INFERRED`: supported indirectly and awaiting direct confirmation.
- `UNKNOWN`: deliberately unresolved.

## Core documents

- [SoC and CPU](SOC_ARCHITECTURE.md)
- [Memory map](MEMORY_MAP.md)
- [Register map](REGISTER_MAP.md)
- [Boot sequence](BOOT_SEQUENCE.md)
- [Flash layout](FLASH_LAYOUT.md)
- [Machine-readable seed specification](mt6261-spec.json)
- [Spec structure/provenance validator](../../tools/validate_hardware_spec.py)
- [Stock firmware analysis crosswalk and open gaps](FIRMWARE_REVERSE_ENGINEERING.md)
- [Existing detailed source/evidence ledger](../HARDWARE_EVIDENCE.md)
- [Pinned legacy project and licensing/provenance](../LEGACY_INTEGRATION.md)
- [Current hardware observations](../HARDWARE_BRINGUP_LOG.md)

## Peripheral source map

The detailed legacy reports remain under
`references/re-mt6261/docs/reports/` at commit
`630d5e3652751ba615e855f7d25c2177e86890c7`. Relevant summaries already
maintained by the Linux project:

| Area | Current detailed source | Current evidence/status |
|---|---|---|
| USB | [USB console roadmap](../USB_CONSOLE_ROADMAP.md), [serial duplication audit](../SERIAL_DUPLICATION_AUDIT.md), `references/re-mt6261/firmware/hal/usb_serial.c` | Linux EP0/EP1/g_serial were physically exercised historically; LavEmu runs scripted EP0/EP1/g_serial paths, not a complete controller model. |
| MSDC | [MSDC audit](../MSDC_AUDIT.md), `references/re-mt6261/firmware/hal/sd.c`, `references/re-mt6261/docs/reports/SD_RESEARCH.md` | A physical CMD0 attempt timed out with and without the FIFO clear; later SD-002 evidence records Linux initialization and eleven successful CMD17 reads on the 32 GB card. These observations are from separate runs and do not establish writable support. R2 details remain unresolved. Related MT8173/MT6582 drivers and MT7628 documentation are `CROSS_REFERENCE` only. LavEmu R2 ordering stays fail-closed; guest block I/O remains incomplete. |
| LCD | [early LCD audit](../LCD_EARLY_CONSOLE.md), `references/re-mt6261/firmware/hal/lcd.c`, panel source | LCD-003 physically rendered interactive black/red/green/blue/white and pattern/text requests over the Linux PIO path; commands returned `Frame submitted.`. Exact orientation, clipping, colour fidelity and fbdev integration remain open. LavEmu captures guest pixels in a synthetic SIF fixture. |
| Keypad | [input audit](../PHASE07_INPUT_AUDIT.md), `references/re-mt6261/firmware/hal/keypad.c` | Physical Linux captures verify all 20 mapped keys individually with expected press/release codes. Simultaneous 1+2 twice emitted codes 2+4 in distinct USB IN transfers; cause and matrix rollover support remain unknown. LavEmu's scripted single-key matrix passes, but does not model this physical anomaly. |
| RTC | [RTC audit](../PHASE07_RTC_AUDIT.md), `firmware/hal/rtc.c` | Physical read access and seconds progression were observed in three stable reads (22, 35, 48). Calendar validation remains invalid because month was 0; root cause and persistence are unresolved. The owner supplied pasted output without a retained raw-log path. |
| NOR | [flash evidence](FLASH_LAYOUT.md), [persistent boot readiness](../PERSISTENT_BOOT_READINESS.md), [flash layout auditor](../UPDATE_AND_RECOVERY.md) | Stock EXT table evidence selects entry 3 `EF 70 16`; entry 2 `C2 20 16` is an alternate Macronix candidate. Current silicon has not been re-read. LavEmu has host-only COW regular-file images with caller-supplied geometry; no guest NOR controller or boot path. |
| GPIO / pins | `firmware/hal/mt6261.h`, `firmware/hal/gpio.c`, `firmware/main.c` pin-init calls | Pin function/register behavior must be narrowed per peripheral. |
| Cache / MPU | [cache feasibility](../CACHE_FEASIBILITY.md), `MPU_RESEARCH.md`, startup source | The recent F-next physical artifact identifies AHB cache as enabled and records a successful cold boot. Cache speedup, DMA coherency, and complete peripheral-interaction acceptance remain open under OPT-02; this does not establish conventional process isolation. |
| Watchdog | [known issues](../KNOWN_HARDWARE_ISSUES.md), `firmware/boot/start.S`, WDT definitions in `mt6261.h` | Reset behavior and timing are not modeled yet. |
| Power / battery | `firmware/hal/pmu.c`, `firmware/hal/rtc.c`, `firmware/main.c` | Only documented read-only state is eligible initially; no emulator write side effects yet. |
| Audio | `docs/reports/AUDIO_RESEARCH.md`, `firmware/hal/audio_pcm.c` | Legacy PCM/DSP path is unresolved; optional to first emulator gate. |

## Private firmware handling

`references/re-mt6261/dump.bin` is a 4 MiB stock flash dump containing
device-unique NVRAM according to the legacy README. `brom.bin` is a 64 KiB
BootROM dump. Both remain inside the pinned legacy submodule. Do not copy,
commit or distribute them, strings from private records, credentials, IMEI,
RF calibration, or generated binary slices. Research reports may cite
addresses and method without reproducing personal data.
