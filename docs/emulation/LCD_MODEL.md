# LavEmu LCD fixture

Updated: 2026-12-25

LavEmu now has an opt-in, strict fixture for the Linux early LCD driver's
SIF protocol. `VirtualLcdPanel` represents a 128 × 160 RGB565 panel and stores
guest-written pixels in a 40 KiB host-side framebuffer. Host framebuffer
storage is not added to guest RAM.

The fixture models only the register widths and operations exercised by the
isolated Linux LCD initialization path: controller setup, command/data ports,
the panel-ID read sequence, 2A/2B address windows, 2C pixel writes and display
on/off. It supports named synthetic ID profiles `st7735s` (`0x89f0`) and
`gc9106` (`0x9108`). GPIO, gate, PMU ISINK and PMU clock fixtures are enabled
only when `--lcd-panel` is selected. Unknown addresses, widths, values,
windows and writes beyond a window fault the guest. A bounded event prefix
and framebuffer digest are included in the result JSON.

These are explicit software fixtures, not silicon reset values. The model does
not validate the real panel ID, GPIO electrical state, clock tree, SIF timing,
backlight behavior or panel acceptance. The actual target LCD path still omits
the legacy GPIO direction/pull/output setup table noted in
[`LCD_EARLY_CONSOLE.md`](../LCD_EARLY_CONSOLE.md). Therefore passing this model
does not resolve the physical white-screen issue.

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
  > build/out/mt6261-emulator-lcd/lcd-regression.json
```

With `--lcd-panel`, the command succeeds only if the real guest reaches its
existing IRQ-gate checkpoint without a modeled fault, the fixture observes
display-on, the last full-screen window receives exactly 20,480 pixels, and no
pixel overflow occurs. This is a synthetic peripheral-contract regression;
it is not a physical-hardware test or a complete LCD controller model.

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

Six unit tests cover panel ID read ordering, RGB565 window/pixel order,
invalid and incomplete address windows, partial-pixel interruption, strict
overflow behavior and opt-in setup fixtures. A fresh 8,000,000-instruction
actual guest run passed after these stricter checks: the synthetic ST7735S
profile saw 24 commands, 81,995 data bytes, the full 20,480-pixel window, and
zero overflow. Its result is `build/out/mt6261-emulator-lcd/lcd-strict-window-regression.json`,
SHA-256 `e1649d60b8067aa853c6296bbdfc03d80d25dff7904ecdf11dfcc7ec84a74ad9`.
This remains synthetic emulator evidence, not physical panel validation. Run all emulator tests
with:

```sh
PYTHONPATH=emulator python3 -m lavemu selftest
```
