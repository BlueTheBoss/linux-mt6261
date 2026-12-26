# LavOS — Pre-Stage 3 Acceptance Baseline

Date: 2026-12-26
Branch: `main` (annotated tag: `lavos-pre-stage3`)
Canonical configuration: **`configs/mt6261_usb_dev_sd_native_defconfig`**

## Acceptance Gates

| Gate | Requirement | State | Evidence |
|---|---|---|---|
| GATE 1 — Repository integrity | Clean `main`, pinned submodule `630d5e3`, preserved worktrees | `HOST_VALIDATED` | `fix/msdc-sd` (`cedf9b9`) & `stage2/lavemu` (`0b01821`) preserved; starting regressions passing. |
| GATE 2 — Virtual native MMC | `CMD9`, `CMD13`, `ACMD51`, `ACMD13`, `CMD6` query, `CMD17` PIO FIFO, partition detection, CRC32 match, read-only, fault injection | `EMULATOR_VALIDATED` | Actual `mt6261-usb-dev-sd-native` guest printed `mmcblk0: p1`, `ro=1 sectors=1024`, `crc32 LBA0=a91af21c last=6c53849d repeat=a91af21c` (exact host oracle match), `SD-002 check=0 CMD17=11 new=3`. `20/20` SD/MSDC unit tests pass. |
| GATE 3 — Integrated emulator | Canonical Linux guest reaches userspace with USB, LCD, fbdev, keypad, LED, native virtual SD | `EMULATOR_VALIDATED` | `41.56 s` host (`30,366,097` insts, `730,630 inst/s`), `error: None`, USB enum `True`, `help`/`ledon`/`ledoff` 3/3 (`0` errors), `uptime`/`meminfo`/`dmesg` verified. |
| GATE 4 — Frontend | Interactive `PySide6` smoke test (live display, worker thread, pause/reset/close) | `HOST_VALIDATED` | `4/4` frontend unit tests + offscreen Qt smoke test (`2,051,013` live guest instructions, clean pause/reset/close). Desktop manual click-through remains optional. |
| GATE 5 — Physical canonical baseline | RAM-only boot verified | `HARDWARE_VERIFIED` (`8bb9e8ed…`) / `HARDWARE_PENDING` (`07dce19c…`) | Astra `SD-002` `8bb9e8ed…` is `HARDWARE_VERIFIED` (read-only `/dev/mmcblk0`, `mmcblk0p1`, 11 `CMD17` reads, USB enum `12.592 s`). Fresh `main` rebuild `07dce19c…` has identical `text`/`data`/`bss`/`stage.bin` and awaits optional RAM-only LavFlash confirmation. |
| GATE 6 — Memory & performance | Recorded baselines + native MMC overhead | `EMULATOR_VALIDATED` | Recorded below (physical SD-002 vs LED baseline vs LavEmu SD-native). |
| GATE 7 — Regression infrastructure | All suites passing with machine-readable JSON outputs | `HOST_VALIDATED` | `125/125` LavEmu, `8/8` LavFlash, `63/63` host tools, `2/2` `test_msdc_host.py`, `6/6` SYSRAM `stage-boot --selftest`. |
| GATE 8 — Baseline freeze | Docs updated, `main` clean, pushed, annotated tag `lavos-pre-stage3` | `HOST_VALIDATED` | Ready to tag and push. |

## Canonical Artifacts

| Artifact | Size (bytes) | Astra SD-002 (`HARDWARE_VERIFIED`) | Fresh `main` rebuild (`HARDWARE_PENDING`) |
|---|---:|---|---|
| `Image` | `1,575,232` | `8bb9e8ed87216df391ab7dd104ac280e16a758463a34aff2c28835d20ec0ef6f` | `07dce19c8b831bfc55855dc79b7ee3713834bbc7a4f48bc16a5d87f211e4370b` |
| `stage.bin` | `556` | `2efb47bbc62f2abb96b8b22c9c7908c0f77d4d947cd2cfafd5911c1394abe9f3` | `2efb47bbc62f2abb96b8b22c9c7908c0f77d4d947cd2cfafd5911c1394abe9f3` |
| `staged-image.bin` | `1,575,248` | `4d02905fe0c3080014955a3814e81fd4f41e908085b4c07be4fc057e769df9f4` | `d7314bd559eee243b1612521041d1b2fcd1c513bfabdb546f11e84a85662ab70` |

Linked layout: `text` `1,484,364` B, `data` `81,500` B, `bss` `90,904` B, `start_kernel` `0x00167884`, resident end `0x0019ec58`, linked RAM span `1,666,136` B (~`1.59 MiB` of `4 MiB` PSRAM).

Fallbacks preserved: `configs/mt6261_usb_dev_led_defconfig`, `configs/mt6261_usb_dev_integrated_defconfig`.

## Memory Baseline & Native MMC Overhead

| Metric | `mt6261-usb-dev-led` (Physical) | `mt6261-usb-dev-led` (LavEmu) | `mt6261-usb-dev-sd-native` (LavEmu) | MMC Overhead (LavEmu) |
|---|---:|---:|---:|---:|
| `MemTotal` | `2,632 kB` | `2,632 kB` | `2,404 kB` | `-228 kB` |
| `MemFree` | `2,120 kB` | `2,028 kB` | `1,700 kB` | `-328 kB` |
| `MemAvailable` | `1,888 kB` | `1,796 kB` | `1,484 kB` | `-312 kB` |
| `Slab` | `372 kB` | `464 kB` | `540 kB` | `+76 kB` |
| `KernelStack` | `120 kB` | `120 kB` | `144 kB` | `+24 kB` |

Headroom remaining for Stage 3 NOMMU userspace / BusyBox / read-only filesystem: **~`1.45 MiB` `MemAvailable`**.

## Performance Baseline

- **Physical `SD-002`:** `12.592 s` handoff → USB gadget enumeration.
- **Physical `LED-001`:** `12.069 s` handoff → USB gadget enumeration, `26.05 s` total LavFlash boot.
- **LavEmu `accelerated` `mt6261-usb-dev-sd-native`:** **`41.56 s`** host wall-clock (`30,366,097` insts, **`730,630 inst/s`**), virtual `uptime` **`12.47 s`** to userspace.
- **LavEmu `accelerated` `mt6261-usb-dev-led`:** `48.20–51.51 s` host wall-clock (`613k–659k inst/s`).
- *Note:* Historical `strict` runs (`68k–96k inst/s`) used different instruction budgets/workloads and are directional references only.

## Exact Commands (fish)

LavFlash (physical RAM-only boot, select `mt6261-usb-dev-sd-native` when ready):
```fish
cd /home/armevox/linux-mt6261
python3 tools/lavflash.py
```

LavEmu interactive `PySide6` GUI:
```fish
cd /home/armevox/linux-mt6261
python3 emulator/lavemu_gui.py --image build/out/mt6261-usb-dev-sd-native/arch/arm/boot/Image
```

LavEmu headless accelerated canonical SD-native boot:
```fish
cd /home/armevox/linux-mt6261
PYTHONPATH=emulator python3 -m lavemu direct-image build/out/mt6261-usb-dev-sd-native/arch/arm/boot/Image --instructions 60000000 --instructions-per-tick 10000 --execution-profile accelerated --allow-upll-word-access --lcd-panel lcd-002 --msdc-profile verified-a3-r2 --sd-image build/out/synthetic-sd-1024.img --usb-host-led
```

Consolidated host regression suite:
```fish
cd /home/armevox/linux-mt6261
PYTHONPATH=emulator python3 -m unittest discover -s emulator/tests -q; and PYTHONPATH=tools python3 -m unittest discover -s tools/lavflash -t tools -q; and python3 tools/mt6261/test_msdc_host.py; and PYTHONPATH=tools:tools/mt6261 python3 -m unittest tools/mt6261/test_lavos_boot_progress.py tools/mt6261/test_lavos_xfer_protocol.py tools/mt6261/test_usb_serial_regression.py tools/mt6261/test_usb_trace_audit.py tools/mt6261/test_virtual_nor_install.py tools/mt6261/test_flash_layout_audit.py tools/mt6261/test_gfh_audit.py tools/test_validate_hardware_spec.py tools/test_lavos_app_package.py tools/test_lavos_serial_initramfs.py -q
```

## Deferred Objectives (Stage 3+ Scope)

- Physical SD write support, formatting, repartitioning, production SD rootfs.
- Full NOMMU userspace toolchain (uClibc-ng, elf2flt, BusyBox, shell).
- LXF1 production receiver integration.
- Physical RTC calendar write policy & keypad `1+2` rollover.
- Physical USB extended concurrency campaign, PTY-enabled SLOB tuning, external AHB cache/XIP.
- Complete virtual NOR cold boot, persistent installation, audio, LVGL, native apps, LavAI, GSM/GPRS, complete stock firmware emulation, cycle-accurate timing.
