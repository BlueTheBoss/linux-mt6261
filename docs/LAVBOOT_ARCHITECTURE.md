# LavBoot early Linux LCD console and framebuffer

## Initialization point

LavBoot is an opt-in printk console on the source-backed LCD PIO path. The
older `MT6261_EARLY_LCD` path ran from the machine IRQ gate, before the
verified CIRQ/GPT timer path. Linux 3.18.140 initializes platform IRQs and time,
initializes timekeeping and enables local IRQs before `console_init()` invokes
the `.con_initcall.init` table. The LavBoot initcall uses this later point so
the already-running GPT4 can bound SIF waits. It does not reset GPT4.

The initcall initializes the panel using the existing GPIO table and bounded
PIO operations, draws a small `LAVOS` heading, and registers a normal console
with `CON_PRINTBUFFER`. Linux replays its actual printk ring buffer. If LCD
initialization fails, the callback returns without registering the LCD console;
USB serial remains an independent log path. The panel readback `0x13c0` and
strap-based fallback remain unresolved.

## Integrated framebuffer

The integrated candidate adds fbdev with 128×160 RGB565, 256-byte stride and a
single 40 KiB kernel shadow buffer. `/dev/fb0` uses bounded `read` and `write`;
`mmap` is not advertised because this target is NOMMU. `write` copies data in
one-row bounded chunks, then sends the changed row through the existing PIO
address-window and RAM-write sequence. A spinlock serializes each row against
the printk console's PIO writes. The framebuffer and console share the panel;
later kernel text can overwrite pixels that userspace submitted, and a later
frame write can overwrite console text. This is a simple development interface,
not an fbcon-backed graphical stack.

`CON_PRINTBUFFER` is synchronous and can add boot time when the log backlog is
large. No progress percentage is derived from elapsed time. The framebuffer
shadow reflects its initial black fill, framebuffer writes, and console glyph
writes. The partial LavFlash frame validator expects a framed capture with a
sequence, exact 40 KiB length, and CRC32. Guest-to-host capture is excluded
from this milestone. A framebuffer readback or LavEmu screenshot represents
pixels submitted through the software path, not an optical measurement of the
physical panel.

## Build and validation

- `configs/mt6261_usb_lavboot_defconfig`: LavBoot plus existing USB serial.
  Image 985,760 bytes, SHA-256
  `8cff1a90e769f374bd23e6652cf6d157126cd8aae78b62ca2cebc7dfe30b337a`.
- `configs/mt6261_usb_dev_integrated_defconfig`: LavBoot, framebuffer, USB
  serial, keypad and evdev (`# CONFIG_LEGACY_PTYS is not set`,
  `CONFIG_UNIX98_PTYS=y`); RTC, SD and unverified LED class are excluded.
  `lcd_fb_init()` is registered via `late_initcall` (after `fbmem_init`
  creates `fb_class`) and guards on `lcd_live`. Wrapping clears a single
  10-pixel text row rather than holding IRQs off for a full-screen clear.
  Image 1,334,464 bytes, SHA-256
  `3c0a5c1f79091411007bec47c29ede2921fec678fedc18e1743b05cbde3033c5`.
  Package is 1,334,480 bytes, SHA-256
  `cea025351babc3063db4e714a3b018126a1e975a423b56e936f3e655460d7026`.
  Linked text/data/BSS are 1,251,624 / 78,196 / 89,588 bytes; linked RAM span
  is 1,424,052 bytes. The static BSS includes the 40 KiB frame.
- Both images pass the MT6261 artifact and ARM layout audit. The integrated
  image is host-built. LavBoot visibility, printk replay, fbdev registration,
  physical color fidelity, update performance and keypad coexistence remain
  hardware-pending. The current candidate also enables initcall trace.
  Diagnostic pulse loops are disabled in this integrated profile; the old
  sequence costs about 125.8M target NOP iterations.
- Existing LCD-003 evidence covers the prior isolated PIO pattern image only.
  It does not verify this console or the new framebuffer driver.

LavEmu 30M/50M runs on the prior build (`c49d898a…`) confirmed
`mt6261_lavboot_console_init` completed (`display_on: true`, 5,581 commands,
1,854 `ramwr_start`, 400,731 bytes) and initcall #83 (`0x00139550`) was
`pty_init`; trailing PC samples spent the accelerated-GPT4 budget in
`update_wall_time()`. Proceed with one physical RAM boot through LavFlash to
check the splash/log, automatic USB console, keypad and `/dev/fb0` together.
Keep synthetic pixels and physical panel observations as separate evidence.
