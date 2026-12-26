# LavEmu Stage 2 & SD-002 Consolidated Status (`main`)

Consolidated on `main` from:
- **`fix/msdc-sd`** (`cedf9b9`, merge `169d347`): Astra's `SD-001`/`SD-002` native read-only MMC/SDHC implementation, physical evidence, specs, and checkpointed uncommitted docs/tests.
- **`stage2/lavemu`** (`0b01821`, merge `0194b11`): Coherent GPT1/GPT4 timing, `UC_HOOK_BLOCK` `accelerated` execution profile, opt-in 32-bit `UPLL_CON0` flag, threaded `PySide6` frontend, glyph-window LCD acceptance check, and verified A3 `RESP3..0` MSB-first R2 + `CONDD=1` `CMD0` reset models.

Original baseline `872b8a6` remains recoverable in Git history; both development branches and worktrees were preserved.

## Canonical Integrated Configuration

Configuration: **`configs/mt6261_usb_dev_sd_native_defconfig`**

Contains:
- ARM7EJ-S NOMMU Linux 3.18.140 (`CONFIG_SLAB=y`, `# CONFIG_LEGACY_PTYS is not set`)
- Native USB serial (`CONFIG_USB_MT6261=y`, `CONFIG_USB_G_SERIAL=y`, EP1 guard)
- Fast boot (`# CONFIG_MT6261_DIAG_PULSES is not set`)
- LavBoot LCD console & native RGB565 framebuffer (`CONFIG_MT6261_LAVBOOT_CONSOLE=y`, `CONFIG_MT6261_LCD_FRAMEBUFFER=y`)
- Native keypad (`CONFIG_KEYBOARD_MT6261=y`) & keypad LED class (`CONFIG_LEDS_MT6261_KPLED=y`)
- Verified read-only native MMC host (`CONFIG_BLOCK=y`, `CONFIG_MMC=y`, `CONFIG_MMC_BLOCK=y`, `CONFIG_MMC_MT6261_RO=y`)

Fallback configurations preserved: `configs/mt6261_usb_dev_led_defconfig`, `configs/mt6261_usb_dev_integrated_defconfig`.

### Artifact Hashes

| Artifact | Size (bytes) | Astra SD-002 (`HARDWARE_VERIFIED`) | Fresh `main` rebuild (`HARDWARE_PENDING`) |
|---|---:|---|---|
| `Image` | `1,575,232` | `8bb9e8ed87216df391ab7dd104ac280e16a758463a34aff2c28835d20ec0ef6f` | `07dce19c8b831bfc55855dc79b7ee3713834bbc7a4f48bc16a5d87f211e4370b` |
| `stage.bin` | `556` | `2efb47bbc62f2abb96b8b22c9c7908c0f77d4d947cd2cfafd5911c1394abe9f3` | `2efb47bbc62f2abb96b8b22c9c7908c0f77d4d947cd2cfafd5911c1394abe9f3` |
| `staged-image.bin` | `1,575,248` | `4d02905fe0c3080014955a3814e81fd4f41e908085b4c07be4fc057e769df9f4` | `d7314bd559eee243b1612521041d1b2fcd1c513bfabdb546f11e84a85662ab70` |

Linked layout (identical across both builds):
- `text`: `1,484,364` B, `data`: `81,500` B, `bss`: `90,904` B
- `start_kernel`: `0x00167884`
- `Kernel resident end`: `0x0019ec58`
- `Kernel linked RAM span`: `1,666,136` bytes

## Merged Regression Results (`main`)

| Suite | Result |
|---|---|
| LavEmu unit tests (`PYTHONPATH=emulator python3 -m unittest discover -s emulator/tests -q`) | **PASS — 123/123** (`1.84 s`) |
| LavFlash tests (`PYTHONPATH=tools python3 -m unittest discover -s tools/lavflash -t tools -q`) | **PASS — 8/8** (`1.36 s`) |
| Host tools & hardware-spec tests (`test_lavos_boot_progress`, `test_lavos_xfer_protocol`, `test_usb_serial_regression`, `test_usb_trace_audit`, `test_virtual_nor_install`, `test_flash_layout_audit`, `test_gfh_audit`, `test_validate_hardware_spec`, `test_lavos_app_package`, `test_lavos_serial_initramfs`) | **PASS — 63/63** (`2.52 s`) |
| Native MSDC host tests (`python3 tools/mt6261/test_msdc_host.py`) | **PASS — TRACE=0 & TRACE=1** |
| SYSRAM `stage-boot --selftest --stage-budget 300000000` (`mt6261-usb-dev-sd-native`) | **PASS — 6/6** (`16 s`) |
| LavFlash discovery (`build/out/mt6261-usb-dev-sd-native`) | **PASS — `valid=True`** |
| Actual guest `mt6261-usb-dev-led` accelerated userspace (`stage2/lavemu` pre-merge) | **PASS** — `led` (3/3, `51.51 s`), `serial` (4/4, `50.75 s`), `memory` (`MemTotal 2632`, `KernelStack 120 kB`, `uptime 12.56→12.80 s`, `48.20 s`) |
| Actual guest `mt6261-usb-dev-sd-native` in LavEmu (`verified-a3-r2`) | Reached **`CMD9` (`SEND_CSD`)** cleanly after passing `CMD0`/`CMD8`/`CMD55`/`ACMD41`/`CMD2` (verified `RESP3..0` MSB-first)/`CMD3`; stops on unimplemented `CMD9` |

## Commands (fish)

LavFlash (physical RAM-only boot):
```fish
cd /home/armevox/linux-mt6261
python3 tools/lavflash.py
```

LavEmu interactive `PySide6` frontend:
```fish
cd /home/armevox/linux-mt6261
python3 emulator/lavemu_gui.py --image build/out/mt6261-usb-dev-led/arch/arm/boot/Image
```

LavEmu headless accelerated boot (`mt6261-usb-dev-led`):
```fish
cd /home/armevox/linux-mt6261
PYTHONPATH=emulator python3 -m lavemu direct-image build/out/mt6261-usb-dev-led/arch/arm/boot/Image --instructions 45000000 --instructions-per-tick 10000 --execution-profile accelerated --allow-upll-word-access --lcd-panel lcd-002 --usb-host-led
```

Consolidated host regression suite:
```fish
cd /home/armevox/linux-mt6261
PYTHONPATH=emulator python3 -m unittest discover -s emulator/tests -q; and PYTHONPATH=tools python3 -m unittest discover -s tools/lavflash -t tools -q; and python3 tools/mt6261/test_msdc_host.py; and PYTHONPATH=tools:tools/mt6261 python3 -m unittest tools/mt6261/test_lavos_boot_progress.py tools/mt6261/test_lavos_xfer_protocol.py tools/mt6261/test_usb_serial_regression.py tools/mt6261/test_usb_trace_audit.py tools/mt6261/test_virtual_nor_install.py tools/mt6261/test_flash_layout_audit.py tools/mt6261/test_gfh_audit.py tools/test_validate_hardware_spec.py tools/test_lavos_app_package.py tools/test_lavos_serial_initramfs.py -q
```

## Remaining Limitations

- Physical SD driver is **read-only** (`CONFIG_MMC_MT6261_RO=y`); write/erase support is not implemented or authorized.
- LavEmu `VirtualSdCard` / `MsdcController` does not yet implement `CMD9`/`CMD13`/data FIFO `CMD17` PIO for the native Linux MMC driver.
- Physical RTC calendar write policy, physical keypad `1+2` rollover, complete stock firmware execution, and full virtual NOR cold boot remain open.
- Fresh `main` rebuild of `mt6261-usb-dev-sd-native` (`07dce19c…`) is marked `HARDWARE_PENDING`; Astra's `8bb9e8ed…` holds the `SD-002` `HARDWARE_VERIFIED` evidence.
- Historical throughput comparisons (`68k inst/s` on 50M vs `613k–749k inst/s` on 31–80M) used different budgets and workload boundaries; they are directional comparisons, not strictly controlled benchmarks.
