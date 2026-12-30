# MT6261 register map seed

This is a sourced address/width index, not a complete register specification.
No reset values are supplied unless source or observation establishes one.
Side effects and write semantics remain `UNKNOWN` unless separately stated.
Primary definitions are in pinned legacy `firmware/hal/mt6261.h` at
`630d5e3652751ba615e855f7d25c2177e86890c7`; the Linux-patched source and
hardware ledger provide additional context.

`mt6261-spec.json` now gives each listed register an explicit `register_detail`
record: declared access width, reset-state status, partial bit definitions,
read/write semantics, source provenance, register-specific physical evidence,
emulator assumption and unresolved semantics. `unknown` and `not_observed`
are deliberate classifications. They do not imply a reset value or behavior.
The validator rejects missing fields and access-width disagreement.

| Block | Base / register | Width | Source meaning / use | Evidence and uncertainty |
|---|---|---:|---|---|
| Config clock gates | `0xA0010300`, `+4`, `+8`; SET `+0x10/+0x14/+0x18`; CLR `+0x20/+0x24/+0x28` | 32-bit | Three clock-gate banks; legacy says writing one to CLR enables a peripheral clock. | `LEGACY_IMPLEMENTATION`; reset values and all bit meanings unknown. |
| USB clock gate | CTL1 CLR `0xA0010324`, bit 2 | 32-bit | Legacy USB initialization writes bit 2 to enable the USB clock. LavEmu models that exact write only; reset/readback and other bits are unknown. | `LEGACY_IMPLEMENTATION`; source `firmware/hal/usb_serial.c:1194`, Linux UDC patch 0013. |
| USB PLL | `UPLL_CON0 0xA0170140` | 16-bit | Legacy header declares a 16-bit register; cold USB init sets bit 0. Linux UDC patch 0013 instead uses 32-bit `readl`/`writel` at the same address. LavEmu currently rejects the 32-bit read because adjacent-register semantics are unknown. | `FIRMWARE_CONFIRMED` for legacy width/use; Linux width conflict unresolved. |
| USB control | `USB_CTRL_CON 0xA0900240`; byte-wide control offsets `+0x00..+0x17` | 32-bit control, 8-bit indexed registers/FIFO | Legacy uses bit 0 for D+ pull-up and bit 5 for NULLPKT_FIX. LavEmu models scripted EP0 and EP1 traffic. | `FIRMWARE_CONFIRMED`; other bits, reset values, indexed endpoint semantics and host behavior remain incomplete. |
| USB PHY init | `USB_PHY_CON0 0xA09108C0`, `USB_PHY_CON4 0xA09108C4` | 32-bit | Legacy cold USB init sets CON0 bit 11 and clears CON4 bit 15. LavEmu models only this pair/bit sequence with synthetic reset values. | `FIRMWARE_CONFIRMED`; all other PHY registers and reset values unknown. |
| GPIO | `0xA0020000` indexed offsets | 32-bit | DIR, SET/CLR, pull, data in/out and mode macros. | `LEGACY_IMPLEMENTATION`; per-pin electrical mapping is board-specific. |
| GPIO47 strap | `0xA0020018`, `0xA0020410`, `0xA0020C50` | 32-bit | DIR_CLR1 bit 15, DIN1 bit 15, MODE5 bits 31:28. Save direction and mux before sampling. | `LEGACY_IMPLEMENTATION` from hal/lcd.c and hal/mt6261.h. LCD-002 observed a low strap after two ID reads of 0x13c0. |
| WDT | `0xA0030000` offsets `0,4,8,0x1c` | 32-bit | mode, length, restart, software reset. | `LEGACY_IMPLEMENTATION`; BootROM WDT disable sequence documented in source, not an emulator default. |
| CIRQ | `0xA0060000` | 32-bit | mask banks `+0/+4`, set `+0x20/+0x24`, clear `+0x40/+0x44`, status `+0x120/+0x124`, `STA2 +0x1a0`, EOI `+0x1a8`. | `LEGACY_IMPLEMENTATION`; Linux IRQ delivery historically `HARDWARE_OBSERVED`; full priorities/trigger semantics not established. |
| KPD | `0xA00D0000` | 16-bit | status `+0`, MEM1..5 `+4..+0x14`, debounce `+0x18`, enable `+0x24`. | `LEGACY_IMPLEMENTATION`; physical Linux captures verify all 20 mapped keys individually with expected press/release codes. Simultaneous 1+2 input produced codes 2+4 in two captures; matrix rollover support and cause remain unknown. LavEmu validates scripted single-key input only. See [input audit](../PHASE07_INPUT_AUDIT.md). |
| GPT | `0xA00C0000` | 32-bit | GPT1 CON/DAT/STA/PS `+0/+4/+0x10/+0x14`; GPT4 CON/DAT `+0x28/+0x2c`. | `LEGACY_IMPLEMENTATION`; GPT1 IRQ and GPT4 timekeeping were historically `HARDWARE_OBSERVED`; exact active clock is uncertain. |
| I2C | `0xA0120000` | source-defined | Legacy corrects an old PWM mislabel; source has an I2C controller. | `LEGACY_IMPLEMENTATION`; no Linux model/driver here. |
| LCD/SIF | `0xA0450000` | mixed 8/16/32-bit | SIF control/timing/chip-select, ROI/layer, command byte `+0xf80`, data `+0xf90`. | `LEGACY_IMPLEMENTATION`; LCD-002 logged SIF_TIM 0x00102210 and SIF_CS 0x11004040 after ID selection. CPU submission completed. Pixel acceptance remains open. |
| EMI remap | `0xA0510000` | 16-bit | bank remap word. | `LEGACY_IMPLEMENTATION`; RAM boot readback verified value 3 under the established loader, not cold reset value. |
| AHB cache | `0xA0530000` | control 16-bit; op/en 32-bit | control `+0`, operation `+4`, enable `+0x2c`. | `LEGACY_IMPLEMENTATION`; cache remains disabled in Linux. Completion/coherency semantics incomplete. |
| AHB MPU | `0xA0540000` | 32-bit | region starts `+0..0x3c`, ends `+0x40..0x7c`, stride 4. | `LEGACY_IMPLEMENTATION`; exact attribute encoding and abort behavior unresolved. |
| SFI serial-flash interface | `0xA0140000`: MAC_CTL, DIRECT_CTL, MISC_CTL, MISC_CTL2 at `+0/+4/+8/+0xC`; MAC_OUTL/INL at `+0x10/+0x14`; GPRAM `0xA0140800` | 32-bit accesses in recorded BROM/EXT paths | Stock binary analysis records MAC command packing, transfer lengths, and EXT's selected EF7016 table values. Full ready/busy bit semantics conflict across source descriptions and require reconciliation before modeling. | `FIRMWARE_CONFIRMED` for these accesses/table values; controller reset state, timing and complete command semantics unresolved. See `docs/hardware/FLASH_LAYOUT.md` and pinned `re2-artifacts/bromsfi/sfi_init_sites.csv`. |
| PMU / RTC | `0xA0700000`, `0xA0710000` | mixed | PMU resource/ISINK and RTC registers are defined. | `LEGACY_IMPLEMENTATION`; unsafe control writes excluded from initial emulator and unattended experiments. |
| USB | `0xA0900000` | byte endpoint/control registers; PHY words at `0xA09108c0/+4` | indexed EP0/EP1, interrupt, FIFO and controller registers. LavEmu implements a constrained scripted EP0 enumeration and EP1/g_serial host path; direction switching and silicon timing are not fully modeled. | `LEGACY_IMPLEMENTATION`; EP0/EP1/g_serial historically `HARDWARE_OBSERVED`; patch 0021 passed sequential checks. |
| MSDC | `0xA0130000` | 32-bit | [Command, status, clock and GPIO findings](../MSDC_FINDINGS.md) | SD-001A stalled with CONDD bit 0 forced. B completed CMD0 with inherited zero. C verified RESP3 first for R2. SD-002 verified +10 word FIFO reads and BLKDONE-gated completion. Generic pull mask 00f01800 explains the GPIO readbacks. |

## IRQ codes in legacy source

The legacy header assigns GPT `0x17`, KPD `0x15`, USB `0x19`, MSDC `0x1a`,
LCD `0x1c`, UART1 `0x14`, UART2 `0x16`, and WDT `0x1e`. These are
`LEGACY_IMPLEMENTATION` identifiers. Keep interrupt source number distinct
from the Linux virq or emulator event ID.

LavEmu starts with strict unknown-register failures. Read-clear, W1C,
write-only and FIFO semantics must be added per evidence, not inferred from
register names.
