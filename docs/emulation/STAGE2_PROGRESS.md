# LavEmu Stage 2 Progress (`stage2/lavemu`)

Branch: `stage2/lavemu` (branched from Stage 1 closure `872b8a6`)
Worktree: `/home/armevox/linux-mt6261-stage2`
Primary checkout (`/home/armevox/linux-mt6261`) and parallel SD agent worktree were **not** modified.

## Status Summary (E01–E11)

| ID | Area | State | Notes |
|---|---|---|---|
| E01 | Architecture & backend decision | `EMULATOR_VALIDATED` | Unicorn 2.1.4 ARM926 backend + Capstone 5.0.9 + strict CP15/mode guard. See `ARCHITECTURE.md`. |
| E02 | CPU & memory fidelity | `HOST_VALIDATED` | ARM/Thumb, banked SVC/IRQ/FIQ registers, low-vector IRQ/SVC, CP15 rejection, MSR reserved-mode rejection, PSRAM/SYSRAM/NOR bounds, strict unknown-MMIO fault reporting. ARM926 vs ARM7EJ-S differences documented. |
| E03 | Direct Image Linux boot | `EMULATOR_VALIDATED` | Coherent GPT1/GPT4 timeline reaches `start_kernel`, CIRQ, GPT ticks, and LavBoot LCD PIO rendering on `mt6261-usb-dev-led` (`Image` `5dbaa08b…`). |
| E04 | Integrated guest boot (full userspace) | `IN_PROGRESS` | 10M coherent-timer run eliminated the `update_wall_time()` storm (`gpt1=961`, `gpt4=0x0eec53a0`). Remaining wall time inside guest is genuine synchronous `lcd_delay_ticks`/`sif_wait` PIO replay in LavBoot (`2,533` cmds, `194,936` data bytes, `838` `ramwr_start`, `pixel_overflow=0`). |
| E05 | USB transport fidelity | `HOST_VALIDATED` | 18/18 USB unit tests passing including split non-64-byte packet boundaries, duplicate-byte rejection, EP1 completion-IRQ delay stimulus, keypad/LED/RTC/memory response validation. |
| E06 | Virtual SD & block storage | `HOST_VALIDATED` | Fail-closed `unknown-r2` preserved; synthetic SD v2 state machine + COW/read-only sector store retained. Production physical MSDC driver **not** modified. See `SD_MODEL_ASSUMPTIONS.md`. |
| E07 | LCD, framebuffer, keypad, LED, RTC | `HOST_VALIDATED` | Native 128×160 RGB565 panel (`lcd-002`, `st7735s`, `gc9106`), 20 verified keypad keys (`1+2` rollover kept explicitly unresolved), `rtc-001-invalid-month` + `synthetic-valid`, `PMU_KPLED_CON0` (`lavos:keypad`). |
| E08 | Timing correctness & performance | `EMULATOR_VALIDATED` | Fixed GPT1/GPT4 divergence via exact rational accumulator (`GPT4_TICKS_PER_GPT1_TICK = 260410` per `instructions_per_tick`). Added direct MMIO dispatch and MSR/Thumb fast-paths in `cpu.py`/`bus.py`. |
| E09 | Virtual NOR & persistent boot foundations | `HOST_VALIDATED` | Read-only 4 MiB NOR XIP, disposable COW overlays, SFI MAC PIO fixture, GFH/manifest tests, interrupted-update/recovery host tests retained. No physical NOR access. |
| E10 | Consolidated acceptance suite | `HOST_VALIDATED` | Headless `unittest` suite + `lavemu regression` CLI. Note: `test_machine_spec_evidence_sources_exist` requires the `references/re-mt6261` submodule (present in primary checkout, uninitialized in worktree). |
| E11 | Stock firmware research | `IN_PROGRESS` | Preserved local-only analysis notes; no stock firmware dumps or NVRAM redistributed or copied into worktree. |

## Reference Target Artifacts (Read-Only Verified)

Configuration: `configs/mt6261_usb_dev_led_defconfig` (Stage 1 physically verified baseline):

- `Image`: `1,342,816` bytes, SHA-256 `5dbaa08b6c6136e521b62c73c23baf7a4a545d0512efb8fda2c668987c735297`
- `stage.bin`: `556` bytes, SHA-256 `2efb47bbc62f2abb96b8b22c9c7908c0f77d4d947cd2cfafd5911c1394abe9f3`
- `staged-image.bin`: `1,342,832` bytes, SHA-256 `fb3593c3129dca4f0bcc85e2eb2a1d2a87aa2fc733d37cf512a041a0ee106a50`

## Key Technical Findings

### 1. GPT1/GPT4 Timing Fix (`E08`)

Previously, `Gpt.advance_instruction()` jumped `gpt4_dat` by `260,410` ticks (`10 ms`) every `gpt4_instructions_per_step` (e.g. `1` instruction) while GPT1 fired every `10,000` instructions, causing Linux's clocksource to outrun its clockevent by `1,000×–10,000×` and trapping execution inside `update_wall_time()`.

`Gpt._advance_gpt4_coherent()` now uses an exact rational accumulator:
`delta, remainder = divmod(remainder + 260410, instructions_per_tick)`.

Measured on `mt6261-usb-dev-led` (`build/out/stage2-led-10m.json`, 10M instructions, 120.76 host s):
- `gpt_virtual_ticks`: `961`
- `virtual_gpt4.counter`: `0x0eec53a0` (`250,368,928`)
- Ratio: `250,368,928 / 260,410 = 961.44` (exact 1:1 coherence with `instruction_remainder=4413`).
- `error`: `None`
- `pc_samples` no longer stall in `update_wall_time()` (`0x00038xxx`); instead execution advances honestly through LavBoot's `lcd_delay_ticks` (`0x0000ce50`) and `sif_wait` (`0x0000cf10`).

### 2. Performance Fast-Paths (`E08`)

- `emulator/lavemu/bus.py`: `MmioBus.map_unicorn()` dispatches directly to `item.read()` / `item.write()` instead of scanning `self.devices` linearly on every MMIO access.
- `emulator/lavemu/cpu.py`: Reused `cpsr` across `pc_samples` and `_maybe_take_irq()`, skipped `mem_read()` on Thumb instructions, and pre-gated `_reserved_cpsr_mode_write()` with `(word & 0x0db0f000) == 0x0120f000`.

Measured throughput (same `mt6261-usb-dev-led` guest):
- Historical 50M baseline (old divergent GPT4): `735.76 s` (`~67,957 inst/s`)
- 10M coherent-timer run (before fast-paths): `120.76 s` (`~82,810 inst/s`)
- 2M coherent-timer run (with fast-paths): `20.74 s` (`~96,427 inst/s`, `gpt1=161`, `gpt4=0x02817e60`) — **+42% vs historical baseline, +16% from fast-paths**

### 3. Interactive PC Frontend (Optional `PySide6`)

- Launcher: `python3 emulator/lavemu_gui.py [--image PATH]`
- Headless `lavemu` remains completely Qt-free.
- Module: `emulator/lavemu/frontend.py` (3/3 unit tests passing in `emulator/tests/test_frontend.py`).
- Features: Modern Monochrome Brutalist styling, nearest-neighbor scaled `128×160` RGB565 actual guest display, 20-key verified virtual keypad, `PMU_KPLED_CON0` LED indicator, USB serial console, Load/Start/Pause/Reset controls, Image/SD/NOR file pickers, panel profile selector, execution stats, and fault/MMIO diagnostics.

## Commands

Run LavEmu unit tests (inside `/home/armevox/linux-mt6261-stage2`):

```fish
PYTHONPATH=emulator python3 -m unittest discover -s emulator/tests -q
```

Launch interactive frontend:

```fish
python3 emulator/lavemu_gui.py --image /home/armevox/linux-mt6261/build/out/mt6261-usb-dev-led/arch/arm/boot/Image
```

Run headless coherent-timer direct-image probe:

```fish
PYTHONPATH=emulator python3 -m lavemu direct-image /home/armevox/linux-mt6261/build/out/mt6261-usb-dev-led/arch/arm/boot/Image --instructions 10000000 --instructions-per-tick 10000 --lcd-panel lcd-002 --usb-host-led
```
