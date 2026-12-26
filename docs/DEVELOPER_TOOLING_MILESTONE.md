# Developer tooling and boot experience milestone

This milestone is inserted into the existing roadmap; it does not renumber or
replace original phases. Stage 1 physical validation is paused at LED-001 and
resumes there after this milestone. All physical operations remain RAM-only.

## LavFlash status

**State: `HARDWARE_VERIFIED` (essential workflow complete; LCD printk wrapping/polish follow-up noted).**

The host currently lacks Textual (`ModuleNotFoundError`) and Python USB
libraries. LavFlash therefore uses Python's standard-library `curses` UI and
the repository's existing compiled libusb bridge. It does not implement a
second BootROM protocol. Entry point:

```sh
python3 tools/lavflash.py
```

The current implementation provides nine views (dashboard, device, images,
RAM boot, console, display, diagnostics, session history and settings),
keyboard navigation, USB sysfs enumeration labels, integrity-checked image
discovery, existing `lavos_boot.py` invocation, user-writable per-session
metadata/logs, serial bridge attachment and raw transfer trace capture. The
TUI labels enumeration separately from handshake, hardware identification,
jump response and Linux serial interaction. Successful loader return is not
shown as kernel execution proof. Persistent physical installation is absent.

The image catalog requires an MT6261/ARM7EJ-S/NOMMU config, matching image and
package, valid package CRC and address bounds, a matching stage manifest, and
matching artifact records in the audit size report. Missing or corrupt
artifacts are rejected. Selection is explicit before RAM boot. The existing
loader is responsible for handshake, hardware identification, staging,
readback and handoff checks.

The existing helper now reports progress after each completed 1 KiB USB send
chunk, summarized at 64 KiB intervals and payload completion. The loader
streams these records while the same bundled BootROM transaction is running.
LavFlash shows confirmed bytes and a recent host-measured rate; it does not
estimate kernel initialization progress. The helper checksum response and
existing full readback remain the integrity gates.

Console mode is attached with the existing bridge. The bridge's bytes are
retained as a binary transcript and the bridge `--trace` stderr is retained
separately. The interactive console workflow is not yet physically tested
through LavFlash.

## Current validation

- Eight host tests pass: four LavFlash artifact/state cases, three frame
  decoding/CRC cases, and a pseudo-terminal view/navigation/resize test.
  Python bytecode compilation and `git diff --check` pass.
- LavFlash's physical RAM-boot and automatic console workflow have not yet
  been tested.
- `lavos_boot.py` records UTC and monotonic JSONL events for artifact
  validation, bundled USB commands, completed RAM-send chunks, handoff
  response and Linux-gadget observation. Chunk completion comes from the
  existing helper; transaction timings are not described as controller timing.
- LavBoot is registered after platform time initialization and replays the
  actual printk buffer. Its standalone candidate passed the artifact and ARM
  layout audit.
- The integrated USB serial + LavBoot + framebuffer + keypad/evdev image was
  rebuilt and audited after moving `lcd_fb_init()` from `console_initcall` to
  `late_initcall` (after `fbmem_init` creates `fb_class`), adding a 10-pixel
  single-row clear on console wrap, and disabling legacy BSD PTYs
  (`# CONFIG_LEGACY_PTYS is not set`; `CONFIG_UNIX98_PTYS=y` remains enabled).
  Image: 1,334,464 bytes, SHA-256
  `3c0a5c1f79091411007bec47c29ede2921fec678fedc18e1743b05cbde3033c5`;
  package: 1,334,480 bytes, SHA-256
  `cea025351babc3063db4e714a3b018126a1e975a423b56e936f3e655460d7026`;
  SYSRAM stage: 556 bytes, SHA-256
  `2efb47bbc62f2abb96b8b22c9c7908c0f77d4d947cd2cfafd5911c1394abe9f3`.
  Linked text/data/BSS are 1,251,624 / 78,196 / 89,588 bytes; linked RAM
  span is 1,424,052 bytes.
- LavEmu 30M/50M initcall-traced runs on the previous integrated build
  (`c49d898a…`) confirmed `mt6261_lavboot_console_init` completed
  (`display_on: true`, 5,581 commands, 1,854 `ramwr_start`, 400,731 bytes)
  and initcall #83 (`0x00139550`) was `pty_init`. Trailing PC samples
  (`0x00038xxx`) were inside `update_wall_time()`, caused by accelerated GPT4
  advancing ahead of GPT1 IRQs in the synthetic emulator profile.
  LavFlash (`tools/lavflash/tui.py`) resets stale transfer state and switches
  to RAM Boot on start, guards `session.json` updates, caches history, and
  calls `redrawwin()` on console exit; `lavos_boot.py` error output now points
  to `command-XX.stdout`. Host tests pass: LavFlash 8/8, loader progress 1/1,
  LavEmu 111/111. Physical behavior remains pending.
  Frame capture is excluded; the partial host codec is preserved.

## Remaining work in this insertion

1. Run one integrated RAM boot through LavFlash, observe LCD printk output,
   test `fbr`, `fbg`, `fbb`, `fbw`, `fbk`, `fbt`, `keys`, `meminfo`, `uptime`,
   and `interrupts`, and inspect the monotonic host timing log.
2. Keep integrated LCD/framebuffer/USB coexistence `HARDWARE_PENDING` until
   physical observations arrive. Stage 1 remains paused at LED-001.

## Host commands

Run from the repository root:

```sh
python3 tools/lavflash.py
python3 tools/lavflash.py --list-images
python3 tools/lavflash.py --device-status
PYTHONPATH=tools python3 -m unittest tools/lavflash/test_core.py -v
```

The standard-library TUI uses a dark terminal palette and geometric text
rules; it has no third-party runtime dependency. Existing build, loader,
regression and emulator CLI entry points remain available.
