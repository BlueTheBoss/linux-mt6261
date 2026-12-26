# MT6261 LCD and early Linux console

## Baseline and scope

The known-good source state is tagged locally as
`phase3.6-startkernel-4d2ed97`, pointing to repository commit
`4d2ed97154551367aadb73109f6e4708e1b9ac0c`, with the Phase 3.6 Image,
loader and hashes recorded in [MT6261 bring-up](MT6261_BRINGUP.md). The
working tree was clean and `main` matched `origin/main` at inspection time.
The remote could not be queried during this session because network name
resolution failed. The baseline tag is local and has not been pushed.

The legacy reference remains pinned at
`references/re-mt6261` commit
`630d5e3652751ba615e855f7d25c2177e86890c7`. The Linux implementation must
remain independently licensed and maintain source attribution. This document
records findings and does not import the BareOS UI, scheduler or driver
abstractions.

## Hardware evidence

The legacy project reports a 128 x 160 RGB565 panel and two panel families,
ST7735S and GC9106. Its hardware notes report visible UI output in both an
SRAM boot using the 26 MHz crystal and a cold flash boot. This is inherited
hardware evidence for Lava A3 board variant A, not a Linux test and not
independent confirmation for every board revision.

Evidence and implementation references below are relative to the pinned
legacy commit:

| Area | Finding | Evidence and source |
|---|---|---|
| Controller and panel | MT6261 serial LCD interface at `0xA0450000`; panel ID `0x89F0` selects ST7735S, `0x9108` selects GC9106, GPIO47 strap is fallback for implausible reads | CODE and inherited HW, `firmware/hal/mt6261.h:21,80-106`; `firmware/hal/lcd.c:158-216`; `docs/HARDWARE_NOTES.md:60-62,168-179` |
| Power and gates | Firmware enables LCD and SLCD gates through `CLKGATE_CTL0_CLR`; LCD backlight uses PMU ISINK0/1/2 | CODE and inherited HW, `firmware/hal/mt6261.h:34-48,124-146`; `firmware/main.c:3705-3711`; `docs/HARDWARE_NOTES.md:124-150,164-169` |
| GPIO | Stock table configures LCD SIF pins and GPIO47 pull-down; GPIO45 must be switched to mode 1 before reset | CODE and inherited HW, `firmware/hal/lcd.c:97-155`; `docs/HARDWARE_NOTES.md:42-52,172-179` |
| Reset | LCD reset uses `LCD_RSTB` and delays 2 ms, 2 ms, 50 ms in the firmware path | CODE, `firmware/hal/lcd.c:147-155`; the panel's own reset/init timing is in `docs/HARDWARE_NOTES.md:64-109` |
| SIF clock | With MPLL inactive, firmware selects the 26 MHz crystal in `CLK_CONDH[6:4]` and programs SIF timing `0x2210`; inherited report identifies a prior zero-clock white-screen failure | CODE and inherited HW, `firmware/hal/lcd.c:228-257`; `docs/HARDWARE_NOTES.md:172-177` |
| Transfer | Command/data are byte writes to `+0xF80/+0xF90`, paced by a SIF CS read/write barrier and GPT4 ticks; PIO pushes RGB565 high byte then low byte | CODE, `firmware/hal/lcd.c:15-32,44-88,399-413`; inherited disassembly findings in `docs/HARDWARE_NOTES.md:56-62,108-120` |
| Orientation and format | Panel init writes MADCTL `0xD0` for ST7735S and `0xD8` for GC9106; pixel format register `0x3A` receives `0x05` (RGB565) | CODE, `firmware/hal/lcd.c:295-337`; legacy reference geometry `firmware/hal/lcd.h:6-8` |
| PIO/DMA | Firmware's production renderer forces PIO; an experimental LCD ROI DMA path is quarantined after a boot wedge | CODE and inherited HW, `firmware/hal/lcd.c:264-275,438-535`; `docs/HARDWARE_NOTES.md:108-120,168-179` |
| Font | Legacy has a 5x7 uppercase ASCII glyph table and per-pixel PIO drawing; it is not required for the kernel console | CODE, `firmware/hal/lcd.c:665-770` |

The source contains no verified interrupt-driven LCD transfer requirement.
The early path can avoid LCD IRQs and DMA by writing the SIF command/data
ports synchronously. This does not prove that all low-level timings can be
recreated from the Linux handoff.

### Physical Linux rendering confirmation, 2026-12-26

LCD-003, patch 0029, was RAM-booted with the serial gadget. The user confirmed
that `pp`, `pr`, `pg`, `pb`, `pw`, `pk`, and `pt` all rendered on the physical
panel; each command returned `Frame submitted.`. The captured Linux report
shows late-init completion, 20,480 PIO pixel pairs and two 0x13c0 ID reads
with the low GPIO47 strap. This is the first recorded physical confirmation
of visible Linux pixel output. It validates the bounded PIO pattern path,
not a Linux framebuffer device. Exact orientation, clipping and colour
fidelity still need specific observation. Session and hashes are in
`docs/HARDWARE_BRINGUP_LOG.md` under LCD-003.

### Initialization dependencies still requiring explicit validation

The legacy firmware starts GPT4 and opens the LCD/SLCD clock gates before
calling `lcd_init()` (`firmware/main.c:3705-3711`). Its SIF pacing and panel
delays rely on GPT4 (`firmware/hal/lcd.c:18-23,147-155,279-287`). The current
Linux handoff keeps external cache disabled and does not initialize GPT4,
LCD clocks, GPIO pins, PMU clock or ISINK backlight. Thus the legacy LCD
sequence cannot be copied as a call into early Linux unchanged.

Before adding each write, preserve the documented order and width from the
legacy implementation. Use the GPT4 clock and counter only as a bounded
polling delay if the register initialization is audited and isolated from a
future Linux timer owner. Do not use LCD `BUSY` polling as a substitute: the
legacy notes explicitly describe it as unreliable for SIF byte pacing. Do
not probe or write unrelated PMU, reset or clock registers.

The full stock GPIO table writes direction, pulls and modes for multiple
pins, including keypad pins. The first Linux test used a scoped GPIO45–51
subset; that image left the physical screen white. To test the source-derived
board initialization difference, isolated patch 0027 now applies the exact
full legacy table only in the opt-in early LCD diagnostic. This is a
diagnostic comparison, not yet the recommended permanent GPIO policy.

### Linux-versus-legacy GPIO setup audit

Direct comparison of Linux `lcd_console.c` with pinned legacy
`lcd_setup_gpio()` found the scoped test did not reproduce the complete stock
board setup. Patch 0027 applies the documented DIR, DINV, DOUT, PULLEN,
PULLSEL, PUPDEN, RESEN and MODE0–MODE6 words, then switches GPIO45 from its
table mode 0 to mode 1 immediately before pulsing `LCD_RSTB`. The table is at
`references/re-mt6261/docs/HARDWARE_NOTES.md` §2, traced to firmware address
`0x10083c14`; the helper is
`references/re-mt6261/firmware/hal/lcd.c:lcd_setup_gpio()`. The full-table physical run also left the screen white.

The isolated source also follows the documented stock RAM-write start
sequence after `2A/2B/2C`: enable `LCD_INTEN` bit 0, clear bit 15 at
`0xA0450080`, write `LCD_START=0`, then `LCD_START=0x8000` before pixel bytes.
The old Linux path wrote pixel bytes immediately after `2C`. This is a
firmware-confirmed sequence; whether it is sufficient for this Linux panel
path remains a hardware question.

The rebuilt full-table image reached the synthetic IRQ gate. The physical
run provided no LCD register readback. The synthetic LavEmu LCD
fixture now independently rejects pixel data without the legacy transfer-start
sequence, but does not model silicon reset values, electrical GPIO behavior,
or real panel acceptance. See `docs/emulation/LCD_MODEL.md` for the test
boundary.

## Linux console API audit

Linux 3.18.140 `start_kernel()` prints the kernel banner and command line,
sets up the log buffer and traps, then calls `init_IRQ()` before the normal
`console_init()` call (`init/main.c:519-607`). The MT6261 machine's
`init_irq` callback intentionally writes the IRQ-gate checkpoint and parks
(`arch/arm/mach-mt6261/board.c`, patch 0005). Therefore normal console
initcalls are unreachable in the present kernel.

`kernel/printk/printk.c` supplies `struct console` registration and supports
`CON_BOOT` and `CON_PRINTBUFFER`. Registering a console with
`CON_PRINTBUFFER` replays the buffered printk records, including the kernel
banner and messages emitted before LCD registration. A small board-specific
boot-console registration immediately before `init_IRQ()` is the minimal
way to preserve the intentional IRQ gate while making those messages
visible. This uses Linux's printk console path; it is not a second logging
system. Because this is earlier than the usual `console_init()` call, host
build review and staged hardware validation must confirm that the 3.18
printk locks and console registry are safe at this point.

`CONFIG_PRINTK` is enabled. Current config has `CONFIG_TTY` and `CONFIG_FB`
disabled, and `CONFIG_VT` is disabled. A simple `struct console` writer does
not require fbcon or a VT. The stock 3.18 `CONFIG_FRAMEBUFFER_CONSOLE`
depends on framebuffer and VT/TTY infrastructure and is not appropriate for
the first LCD milestone. Kernel font objects include 6-pixel-wide choices,
including 6x10 and 6x11; a 6x8 glyph resource is not configured in this
tree. The smallest early renderer can use a compact static ASCII subset or
the existing kernel font object after measuring its linked size. The font
must remain GPL-compatible and retain upstream attribution if reused.

## Implementation sequence

1. **Solid colour:** isolated polling LCD initialization and full-screen
   RGB565 fill, using no scheduler, IRQ, DMA, or dynamic allocation.
2. **Text:** add a compact monospace bitmap renderer and prove newline,
   wrap and bounded scroll on hardware.
3. **Early Linux registration:** initialize the panel and register a native
   boot console before the current IRQ gate. Set `CON_PRINTBUFFER` to replay
   real buffered kernel output. Retain the LED checkpoints.
4. **Later fbcon:** only after IRQ/timer/platform work permits normal init,
   add a native framebuffer driver and hand off from the boot console to
   `fbcon`. The display backend should expose opaque RGB565 rectangle writes
   and avoid a full-screen RAM buffer when rendering directly is practical.
5. **Future graphics:** a later LVGL port may call the same display backend;
   LVGL is outside this phase.

The progress gate remains the existing intentional halt in `init_IRQ()`.
This phase must not remove it or implement CIRQ/GPT interrupt handling.

## Memory and performance accounting

At 128 x 160 RGB565, a full framebuffer is 40,960 bytes (40 KiB), and two
buffers are 81,920 bytes (80 KiB). A 20-row framebuffer transfer buffer is
5,120 bytes (5 KiB). None is required for a direct SIF PIO renderer. A
6x10 256-glyph font is roughly 2.5 KiB before metadata; a 6x11 font is
roughly 2.75 KiB. Exact object sizes, kernel Image changes and BSS changes
must be measured from the built ELF. A small text cursor and fixed geometry
need only a few static words.

The legacy PIO path transmits two bytes per pixel and paces each byte. A
full-screen clear requires at least 40,960 pixel bytes plus SIF command and
address-window overhead. No Linux-on-device update rate or startup-time
measurement exists yet. Keep `console.write()` bounded per call and avoid
redrawing unchanged glyphs where practical; actual console delay must be
measured on hardware.

## Validation record

The first compile-time solid-colour variant passed `make mt6261-audit` and
was run on hardware with the battery installed. The owner observed a white
screen and the keypad light. The white appearance is also consistent with
a lit blank panel, as the later black-fill test showed. The session is
`build/out/mt6261/hardware/linux-ram-20261224-020153/`.

The Phase 4A Image was 824,480 bytes, SHA-256
`39ad3efb2ef200961bc05dba3a04355e30b57c2c354576e308eed52e966487c8`;
the staged package is 824,496 bytes, SHA-256
`6d2310d9127ac72eb429fe1c4aef7b389035f706c8e81415a7aabe9ecce57c96`.
The build reports text 748,860 B, data 65,556 B, BSS 44,604 B, linked span
868,036 B. Relative to Phase 3.6, text grew 4,836 B, data fell 20 B, and
BSS grew 864 B. The 6x10 font data and LCD code are built in; no framebuffer
or line buffer was added. The boot tool pins the new artifact hashes.

The Phase 4B build disabled solid-only mode and passed `make mt6261-audit`.
`mt6261_lcd_console_init` is present in `System.map`; `CONFIG_PRINTK=y` and
`CONFIG_MT6261_LCD_TEST_SOLID` is unset. The Image is 824,544 bytes, SHA-256
`b3d7ed89b6b641a8412b6034d754aa576793f3add5d38545b0a968f731633a51`; its
staged package is 824,560 bytes, SHA-256
`f7b7f7ace9fb39de9c6656c6f9d88e48a3b800e78e107aeb20ae71443faa0932`.
ELF text/data/BSS are 749,344/65,632/44,604 bytes. The audit reports an
868,100-byte linked RAM span and kernel resident end `0x000dbf04`. The console
adds no framebuffer or line buffer. Host build and symbol checks do not prove
that the console callback runs or that text is visible on the device.

On the first Phase 4B hardware run, the owner saw the keypad light turn on
then off, but the LCD remained white and no text was visible. This does not
verify printk rendering. The LED is cleared just before `register_console()`;
its observed transition is consistent with reaching that call but does not
confirm the call returned or the writer ran. Since the SIF routines report
only completion of bounded waits and writes, panel acceptance is not
independently acknowledged.

Before another console run, an isolated diagnostic will fill black after
display-on and backlight while retaining the IRQ gate. This separates visible
black-pixel transfer from console registration. The battery-installed RAM
loader remains in use; no persistent flash writes are involved.

The Phase 4C black-fill variant passed `make mt6261-audit`. It selects
`CONFIG_MT6261_LCD_TEST_SOLID=y` and sends RGB565 zero after display-on. Image
size is 824,480 bytes, SHA-256
`15f194ec507616c63fba7505af366c6de013bb3eab187a4048f11694d2118517`; the
staged package is 824,496 bytes, SHA-256
`1eecc72b112440514f7b3b26b7f1b5b228a07a53316337a1cf822b7a054dd0f0`. ELF
text/data/BSS are 748,808/65,568/44,604 bytes. The stage remains 556 bytes.
This isolates a black solid transfer; it does not attempt printk registration.

The Phase 4C screen also stayed white, with the keypad LED lit. See the
[hardware log](HARDWARE_BRINGUP_LOG.md) for the session. Pixel transfer is still unverified.

## Stage 1 LCD-002 — serial diagnostics

The two white-screen observations are in the physical log. The full table
matches the 17 little-endian words at stock offset `0x83c14` in the pinned
private dump. GPIO47 fallback previously used `+0x318` and `+0x414`. The
legacy header and `lcd_read_gpio47()` use DIR_CLR1 `+0x018` and DIN1
`+0x410`. Patch 0028 retries an unknown ID once, samples the strap only if
both reads are unknown, then restores direction and mux. GPIO47 bit 15
selects GC9106 when high. This is a legacy rule with physical ID pending.

The driver now configures SIF before the GPIO45 reset pulse, repeats reset
for GC9106 and waits 15 ms after ST7735S setup, following pinned `hal/lcd.c`.
Stock Thumb code at `0x10034d70` confirms GPIO45 mode 1 and halfword reset
writes. The arguments to the stock delay helper are 10, 10 and 50. Linux
uses the legacy 2/2/50 ms delays. At `0x1002973e` stock reads a dummy
halfword, clears the low three CS bits and writes back CS before two byte
reads at `0x1002974c`. Legacy keeps the selector active across the reads.
This run follows legacy. The stock difference remains a hypothesis.

The driver retains the stock RAMWR start and bounded GPT4 polling. Legacy
PIO streams bytes with pacing alone after the initial barrier. Linux uses
the CS barrier for each byte, high byte first. Both use RGB565 format 05,
MADCTL D0 or D8 and inclusive 0–127 / 0–159 bounds. Linux requests LCD_INTEN
bit 0 for the stock start sequence. It uses no LCD IRQ handler or DMA wait.
The final summary describes completed CPU operations. Panel acceptance
requires a visible change.

| Step | Last completed operation |
|---|---|
| 1 | Linux late init reached |
| 2 | LCD diagnostic entered |
| 3 | Board GPIO table and drive strength |
| 4 | LCD/SLCD gate request and SIF clock selection |
| 5 | Controller reset and SIF setup |
| 6 | GPIO45 reset pulse and settling delay |
| 7 | ID selection, including retry or strap if needed |
| 8 | Panel commands and delays |
| 9 | Column and row windows |
| 10 | RAMWR and controller start |
| 11 | At least one complete RGB565 pair |
| 12 | All 20,480 pairs submitted |
| 13 | Display-on command, 16 ms delay and backlight writes |

The trace records the latest step in BSS. A bounded timeout returns to Linux
with the last step and pixel count in `dmesg`. The summary reports the first
ID, retry (zero when unused), strap (-1 when unused), chosen panel, MODE5
before reset, CLK_CONDH, SIF_TIM and SIF_CS. The bFLT command reads the last
512 bytes of printk. An MMIO bus stall can prevent the summary and USB
startup. The existing kernel entry landmarks remain available.
