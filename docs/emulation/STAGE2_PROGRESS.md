# LavEmu Stage 2 Final Progress & Merge-Readiness (`stage2/lavemu`)

Branch: `stage2/lavemu` (branched from Stage 1 closure `872b8a6`)
Worktree: `/home/armevox/linux-mt6261-stage2`
Primary checkout (`/home/armevox/linux-mt6261`) and Astra's SD worktree (`/home/armevox/linux-mt6261-sd`, branch `fix/msdc-sd`) were **not** modified.

## Acceptance Gates

| Gate | Requirement | State | Evidence |
|---|---|---|---|
| GATE 1 — Environment | Pinned submodule initialized; all applicable unit tests passing | `EMULATOR_VALIDATED` | `references/re-mt6261` pinned at `630d5e3`; **`121/121` LavEmu unit tests pass** (`2.76 s`). |
| GATE 2 — Emulator timing | Coherent GPT1/GPT4 timeline; no `update_wall_time()` divergence | `EMULATOR_VALIDATED` | Exact rational accumulator (`260,410` GPT4 ticks per `instructions_per_tick`). Verified 1:1 coherence across 2M, 10M, 31M, and 80M runs. |
| GATE 3 — Integrated boot | Actual `mt6261-usb-dev-led` kernel reaches interactive userspace | `EMULATOR_VALIDATED` | Real serial greeting + interactive `help`, `txprobe`×3, `ledon`, `ledoff`, `uptime`, `meminfo` verified in **`48–52 s`** host wall-clock (`error: None`, `0` integrity errors). |
| GATE 4 — Peripheral integration | LCD, fbdev, keypad, LED, USB working together | `EMULATOR_VALIDATED` | LavBoot active (`6,625` cmds, `495,875` data bytes, `2,202` `ramwr_start`, `pixel_overflow: 0`), `led_writes` `3→0`, USB EP0 5/5 + EP1 verified, 20-key keypad model verified (`1+2` rollover kept explicitly unresolved). |
| GATE 5 — Frontend | Interactive `PySide6` PC frontend responsive & validated | `HOST_VALIDATED` | Background worker thread + lock, nearest-neighbor `128×160` RGB565 actual guest pixels, 20-key virtual keypad + host key bindings, LED state, live serial RX/TX, `accelerated`/`strict` selector. `4/4` frontend unit tests pass. |
| GATE 6 — Performance | Matched benchmarks & practical boot profile | `EMULATOR_VALIDATED` | `UC_HOOK_BLOCK` `accelerated` profile achieves **`613k–749k inst/s`** (~**9–11×** faster than historical `68k inst/s`), bringing full userspace boot down to **`48–52 s`**. |
| GATE 7 — Regression | Consolidated acceptance artifacts & explicit limitations | `EMULATOR_VALIDATED` | `121/121` unit tests + `6/6` SYSRAM `stage-boot --selftest` + `led`/`serial`/`memory` actual guest JSON reports under `build/out/`. |
| GATE 8 — Integration readiness | Clean commits, clean tree, Astra checklist, merge report | `EMULATOR_VALIDATED` | Ready for reviewed merge into `main`; **do not auto-merge**. |

## LavBoot Polling Bottleneck Root Cause & Acceleration

- Disassembly of `mt6261-usb-dev-led` (`vmlinux`) proved `sif_wait()` (`0x0000cf10`) calls `lcd_delay_ticks(22)` (`0x0000ce50`, timeout `0x16` ticks) after **every** LCD command and pixel byte.
- With coherent GPT1/GPT4 timing (`26.041` GPT4 ticks per instruction), `lcd_delay_ticks(22)` exits on the first poll, so the cost was **~200k–495k `sif_data()` calls** executing per-instruction Python `UC_HOOK_CODE` callbacks.
- Implemented an explicit two-profile architecture:
  - **`strict`** (default): per-instruction `UC_HOOK_CODE`, full CP15 & MSR reserved-mode checks, 16-bit `UPLL_CON0` by default.
  - **`accelerated`** (opt-in `--execution-profile accelerated`): `UC_HOOK_BLOCK` basic-block hook + `Gpt.advance_instructions(n)` exact rational stepping. Preserves **all** MMIO callbacks, memory bounds, IRQ/SVC routing, GPT1/GPT4 coherence, and guest-generated LCD pixels — zero skipped instructions, zero fabricated output.
- Added opt-in `--allow-upll-word-access` for physically verified `mt6261_usb_dev_*` kernels that use 32-bit `readl`/`writel` on `UPLL_CON0` (`0xA0170140`), leaving the legacy 16-bit strict check intact by default.

## End-to-End Actual Guest Results (`mt6261-usb-dev-led`)

Reference artifact (read-only verified, unmodified):
- `Image`: `1,342,816` bytes, SHA-256 `5dbaa08b6c6136e521b62c73c23baf7a4a545d0512efb8fda2c668987c735297`
- `stage.bin`: `556` bytes, SHA-256 `2efb47bbc62f2abb96b8b22c9c7908c0f77d4d947cd2cfafd5911c1394abe9f3`
- `staged-image.bin`: `1,342,832` bytes, SHA-256 `fb3593c3129dca4f0bcc85e2eb2a1d2a87aa2fc733d37cf512a041a0ee106a50`

| Run | Profile | Instructions | Host Time | Rate | Result |
|---|---|---:|---:|---:|---|
| Historical 50M (divergent GPT4) | old strict | `50,000,000` | `735.76 s` | `67,957 inst/s` | Stalled in `update_wall_time()` |
| Coherent 10M (pre-fast-path) | strict | `10,000,000` | `120.76 s` | `82,810 inst/s` | Passed `update_wall_time()`; in LavBoot |
| Coherent 2M (fast-path) | strict | `2,000,000` | `20.74 s` | `96,427 inst/s` | Exact GPT1/GPT4 (`161` / `0x02817e60`) |
| `stage2-led-accel-80m.json` | accelerated | `80,009,411` | `106.77 s` | `749,332 inst/s` | Reached userspace + `help` (`error: None`) |
| `stage2-accept-led.json` | accelerated | `31,603,423` | `51.51 s` | `613,527 inst/s` | **PASS** — `help`, `ledon`, `ledoff` (3/3, 0 errors) |
| `stage2-accept-serial.json` | accelerated | `31,590,125` | `50.75 s` | `622,421 inst/s` | **PASS** — `help`, `txprobe`×3 (4/4, 0 errors) |
| `stage2-accept-memory.json` | accelerated | `31,785,989` | `48.20 s` | `659,420 inst/s` | **PASS** — `MemTotal 2632`, `MemFree 2028`, `MemAvailable 1796`, `Slab 464`, `KernelStack 120 kB`, `uptime 12.56 → 12.80 s` |
| `stage2-stage-selftest.json` | stage-boot | 6 cases | `13.00 s` | — | **PASS** — 6/6 valid + fault-rejection profiles |

Compare physical silicon reference (`ram-mt6261-usb-dev-led-20261226T130854.160977Z`):
- Physical `MemTotal`: `2632 kB` (LavEmu: `2632 kB`)
- Physical `KernelStack`: `120 kB` (LavEmu: `120 kB`)
- Physical handoff→USB enum: `12.069 s` (LavEmu virtual `uptime`: `12.56 s`)

## Commands (fish)

Unit tests (121/121):
```fish
cd /home/armevox/linux-mt6261-stage2
PYTHONPATH=emulator python3 -m unittest discover -s emulator/tests -q
```

Headless accelerated boot (`mt6261-usb-dev-led`):
```fish
PYTHONPATH=emulator python3 -m lavemu direct-image /home/armevox/linux-mt6261/build/out/mt6261-usb-dev-led/arch/arm/boot/Image --instructions 45000000 --instructions-per-tick 10000 --execution-profile accelerated --allow-upll-word-access --lcd-panel lcd-002 --usb-host-led
```

Interactive `PySide6` frontend:
```fish
python3 emulator/lavemu_gui.py --image /home/armevox/linux-mt6261/build/out/mt6261-usb-dev-led/arch/arm/boot/Image
```

## Merge-Readiness & Known Limitations

- Commits on `stage2/lavemu` since `872b8a6`: `942e1de` + this final acceptance commit.
- Optional dependency: `PySide6` (`6.12.1`) only needed for `emulator/lavemu_gui.py`; headless `lavemu` is Qt-free.
- Submodule requirement: `references/re-mt6261` pinned at `630d5e3652751ba615e855f7d25c2177e86890c7`.
- Known limitations (kept explicitly open, **not** claimed resolved):
  - Physical `SD-001` (`CMD0`), physical RTC calendar write policy, and physical keypad `1+2` rollover remain open.
  - `unknown-r2` remains fail-closed pending Astra's physical logs on `fix/msdc-sd`.
  - Complete stock firmware execution and full virtual NOR cold boot remain research objectives.
  - Note: CLI `direct-image --lcd-panel` exit check expects `pixel_count_last_window == 128*160`; LavBoot writes small glyph windows (last window `60` pixels, `pixel_overflow: 0`).
