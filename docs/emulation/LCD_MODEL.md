# LavEmu LCD fixture

Updated: 2026-12-26

LavEmu now has an opt-in, strict fixture for the Linux early LCD driver's
SIF protocol. `VirtualLcdPanel` represents a 128 × 160 RGB565 panel and stores
guest-written pixels in a 40 KiB host-side framebuffer. Host framebuffer
storage is not added to guest RAM.

The fixture models only the register widths and operations exercised by the
isolated Linux LCD initialization path: controller setup, command/data ports,
the panel-ID read sequence, 2A/2B address windows, the stock `LCD_INTEN` / ROI /
`LCD_START` RAM-write handshake, 2C pixel writes and display on/off. It
supports named synthetic ID profiles `st7735s` (`0x89f0`) and
`gc9106` (`0x9108`). GPIO, gate, PMU ISINK and PMU clock fixtures are enabled
only when `--lcd-panel` is selected. Unknown addresses, widths, values,
windows and writes beyond a window fault the guest. A bounded event prefix
and framebuffer digest are included in the result JSON.

These are explicit software fixtures, not silicon reset values. The model does
not validate the real panel ID, GPIO electrical state, clock tree, SIF timing,
backlight behavior or panel acceptance. The isolated Linux source now applies
the complete documented board GPIO table and the transfer-start handshake.
The model validates those table values against legacy-source evidence. Passing
this model does not resolve the physical white-screen issue.

## Integrated LavBoot timing profile

The integrated image now has an optional `--gpt4-instructions-per-step`
accelerator. The default keeps the existing GPT4 counter and GPT1 interrupt
cadence at the same configured instruction interval. In the accelerated
profile, only the synthetic GPT4 counter advances more frequently; GPT1 IRQs
retain `--instructions-per-tick`. The result JSON records both settings and
the final counter. This exists to avoid spending most of an instruction
budget in the guest's bounded SIF timing polls. It is an emulator execution
profile, not a physical frequency model.

The integrated Linux run has reached actual LavBoot SIF initialization,
screen fill and printk glyph writes with `--lcd-panel lcd-002`. A successful
run still requires reaching the scripted Linux USB serial and keypad
acceptance conditions. Frame output is guest-generated synthetic fixture data
and is not physical panel verification.

## Reproduce the actual guest test

From the repository root, build the isolated black-fill image and its regular
handoff audit artifacts:

```sh
make build CONFIG="$PWD/configs/mt6261_emulator_lcd_defconfig" \
  BUILD_DIR="$PWD/build/out/mt6261-emulator-lcd" \
  MT6261_BUILD_DIR="$PWD/build/out/mt6261-emulator-lcd" JOBS=4
make mt6261-stage-diagnostics \
  MT6261_BUILD_DIR="$PWD/build/out/mt6261-emulator-lcd"
mkdir -p build/out/mt6261-emulator-lcd/handoff
python3 tools/mt6261/audit.py build/out/mt6261-emulator-lcd
```

Run the real target Image through the bounded emulator with an explicit panel
fixture. `instructions_per_tick=1` is an accelerated virtual timing profile,
not a physical clock rate:

```sh
PYTHONPATH=emulator python3 -m lavemu direct-image \
  build/out/mt6261-emulator-lcd/arch/arm/boot/Image \
  --instructions 8000000 --instructions-per-tick 1 --lcd-panel st7735s \
  --lcd-ppm build/out/mt6261-emulator-lcd/lcd-guest-frame.ppm \
  > build/out/mt6261-emulator-lcd/lcd-regression.json
```

With `--lcd-panel`, the command succeeds only if the real guest reaches its
existing IRQ-gate checkpoint without a modeled fault, the fixture observes
display-on, the last full-screen window receives exactly 20,480 pixels, and no
pixel overflow occurs. This is a synthetic peripheral-contract regression;
it is not a physical-hardware test or a complete LCD controller model.

`--lcd-ppm PATH` writes the fixture's captured 128 × 160 RGB565 pixels as a
dependency-free P6 RGB image. It requires an explicit `--lcd-panel` profile
and exports the current virtual panel surface, including black pixels for
areas the guest did not write. The image is useful for inspecting guest output
and is not a hardware screenshot.

The observed build was Linux 3.18.140 Image size 1,002,016 bytes, SHA-256
`d0e27c8814ef6b873af8c149003203016789221cc5129452af2c919f6ad61bfc`.
It reached the intentional IRQ gate at the 8,000,000-instruction budget,
selected synthetic panel ID `0x89f0`, sent 24 commands, wrote 81,995 data
bytes, completed the final 128 × 160 black fill with zero overflow, and turned
the modeled display on. The JSON result is in ignored build output at
`build/out/mt6261-emulator-lcd/lcd-regression.json`, SHA-256
`006133921f62219dbf482aa8af16b302f51fe3c51ab76b4af7df912eb070459a`.
The all-zero framebuffer hash is expected for the black-fill diagnostic and
is not evidence that the physical display rendered black.

## Full board GPIO table regression

Tracked patch 0027 changes the isolated LCD test from a masked GPIO45–51
subset to the exact DIR, DINV, DOUT, PULLEN, PULLSEL, PUPDEN, RESEN and
MODE0–MODE6 values documented from the pinned legacy board table. The strict
`KeypadGpio(lcd_enabled=True)` fixture accepts those exact values, checks the
GPIO45 reset-mode transition, and rejects mismatches. Eight focused unit
tests pass. The current 1,002,016-byte Image
`f4e2b75edcecda43242d34c463f69f39788acd0760c69140b9794e92e1ae4b1a` reached
the IRQ gate in 8,000,000 instructions; the fixture observed ID `0x89f0`,
display-on, two RAM-write starts and exactly 20,480 pixels without overflow.
The physical full-table run left the panel white. The fixture has no electrical or timing evidence to explain that result.

## Earlier masked GPIO regression

Seven unit tests cover panel ID read ordering, RGB565 window/pixel order,
invalid and incomplete address windows, partial-pixel interruption, strict
overflow behavior, rejection of pixel bytes before the RAM-write handshake,
and opt-in setup fixtures. The current isolated guest candidate passed at
8,000,000 instructions. Its Image is 1,002,016 bytes, SHA-256
`5b5fae27f485f64945eb4d4edcb219d8d2a0979bddaf8df5c62d8ee95266800c`; ELF
text/data/BSS are 918,472/73,012/48,436 bytes. The synthetic ST7735S profile
saw two stock RAM-write starts, 24 commands, 81,995 data bytes, the full
20,480-pixel final window and zero overflow. This remains emulator evidence,
not physical panel validation. The captured actual-guest result is
`build/out/mt6261-emulator-lcd/lcd-gpio-ramwr-regression.json`, SHA-256
`c87b56e661979dfc163e0a534ea081a42ced049d4f27fdfeb1654014f9a0dc6f`.
It reports `hardware_verified: false`. Run all emulator tests with:

```sh
PYTHONPATH=emulator python3 -m lavemu selftest
```

The headless PPM export was exercised against the same 1,002,016-byte guest
Image (SHA-256
`5b5fae27f485f64945eb4d4edcb219d8d2a0979bddaf8df5c62d8ee95266800c`) at a
10,000,000-instruction budget. The resulting 61,454-byte P6 file has SHA-256
`1941471555302e96816ac4081c35c002dc90eed77a6bab432101a0171dff69de`; its
pixel payload contains 61,440 RGB bytes and one color (black), matching the
guest's black-fill diagnostic. This is emulator output only. The suite now
has 95 passing unit tests, including exact RGB565-to-RGB888 primary-color and
geometry checks for PPM export.

## LCD-002 readback replay

The explicit `lcd-002` fixture returns 0x13c0 twice and supplies a low
GPIO47 strap, based on the physical serial report. The other two ID
profiles remain synthetic. The physical chip identity remains open. The
10 focused tests include rejected invalid offsets and reads before mux
setup. Replay the isolated ARM initcall with

```sh
python3 emulator/lcd_probe.py build/out/mt6261-usb-lcd-diag
```

This run stubs printk, masks IRQs and accelerates GPT4. It returned at
1,729,414 instructions with the expected ID retry, fallback, restored GPIO,
step 13, full pixel count and display-on. Result SHA-256
`3c903eba7359d341d1b7f1e831c153906a5776b25df23e0cb0abd05481c02d61`.
The full serial guest exhausted its 22M budget at 96 pixels. See the
hardware log for the distinction between these runs.
