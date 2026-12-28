# LavOS Persistent GUI Deployment Guide

> [!IMPORTANT]
> **Classification**: Experimental persistent GUI development artifacts (not a production release). All flashing is owner-operated via `tools/lavflash.py`.

## 1. Reviewed NOR Installation Window (`0x00A000–0x1FC000`)

| Region | Range | Size | Status |
|---|---|---|---|
| Protected bootloader | `0x000000–0x00A000` | `40,960` B (`40.0 KiB`) | **UNTOUCHED** |
| Reviewed LavOS slot | `0x00A000–0x1FC000` | `2,039,808` B (`1,992.0 KiB`) | Target slot |
| Protected settings pool | `0x1FC000–0x200000` | `16,384` B (`16.0 KiB`) | **UNTOUCHED** |
| Preserved PSL/FTL/NVRAM | `0x200000–0x400000` | `2,097,152` B (`2,048.0 KiB`) | **UNTOUCHED** |

## 2. Retained Persistent GUI Artifacts (Exact Measurements)

| Artifact | Canonical Path | Payload Size | Payload End | 4 KiB Erase Size | Erase End | Headroom | SHA-256 | Physical Status |
|---|---|---:|---|---:|---|---:|---|---|
| **GUI v5** (first physically working GUI) | `build/out/lavos-persistent-gui/lavos-gfh-gui-v5-0x00a000.bin` | `1,186,080` B (`1,158.3 KiB`) | `0x12B920` | `1,187,840` B (`1,160.0 KiB`) | `0x12C000` | `851,968` B (`832.0 KiB`) | `edfb28471f7a6ce06b01da9f8283f37a907b46e43440c2f109e5e78bb942dea9` | **HARDWARE_DISPLAYED** (slow input, fast clock) |
| **GUI v6** (redraw throttle, clean) | `build/out/lavos-persistent-gui/lavos-gfh-gui-v6-0x00a000.bin` | `1,186,080` B (`1,158.3 KiB`) | `0x12B920` | `1,187,840` B (`1,160.0 KiB`) | `0x12C000` | `851,968` B (`832.0 KiB`) | `d706022bd094cd1ebd2360ddce939a946e2ea6cf5fbb802e680060ca2b6c1613` | **HARDWARE_PENDING** (staged at default slot path) |
| **Boot stub** | `build/out/lavos-persistent/nor_boot_stub.bin` | `432` B | — | — | — | — | `0cbdc67b85e9e840efb1026712c2f340041ebc547ea395f13205659d0986916d` | **HARDWARE_VERIFIED** (16-retry `RTC_BBPU` latch) |

> [!NOTE]
> A separate development Image was freshly built from the current pinned source and all 52 patches using `configs/mt6261_lavos_gui_dev_defconfig`. Its SHA-256 is `f535c73771cda94eca7fcc9d5c2f5eea98a4f87aa71f32b59c0ba9fed24e2921`; it reached the retained v6 shell home screen in LavEmu using direct-image mode and a synthetic RTC. That development Image has not been packaged into or installed as either persistent artifact above. The source-built current LavShell and physical acceptance remain open. See [`evidence/product/pe01-integrated-lavemu.json`](evidence/product/pe01-integrated-lavemu.json).

> A later timing candidate was rebuilt from all 53 patches after correcting the uClibc/Linux 3.18 time ABI. Its Image SHA-256 is `a19b30c47de1ad30885f73f5870a26bd2827146e42cd651f8c6ade2adb07262f`. LavEmu ran `lavtime` through virtual USB serial; this is emulator-only evidence and is not a persistent installation candidate. See [`evidence/product/pe02-time-abi-lavemu.json`](evidence/product/pe02-time-abi-lavemu.json).

> [!WARNING]
> `build/out/lavos-persistent/lavos-gfh-0x00a000.bin` currently holds **GUI v6** (`d706022b...`). Keep your verified private 4 MiB NOR backup available for recovery; do **not** commit private backups to Git.

## 3. Retained Supporting Artifacts (`build/out/gui-retained/`)

- `lavshell.bflt` (v6, compact `<256 KiB` order-6 profile): `51dcab3f726dcc6563600d065d2423a469cba4558adb27cdf1c7476bb8670d92`
- `gui_run_init.bflt` (v3 summary + `/bin/lavsh` on `/dev/ttyGS0`): `dac9f296d8f19c5b44745773217e911bbd9a9ba87efa610b26bff2de55863a01`
- `Image-mt6261-gui-dev`: `2703133d67e587a46e1bd1e45ff239a19419107d0e0847d0fbfa7f31d5ff7f9d`
- `hello_native.lavpkg`: `0aa446e5181422c91b2e6ab8ad0c02fdd703b0734b1f29a2bbf3a3427aa12c40`
- `hello_lavos.lavpkg`: `aa7098b0d71ce12450e96be56ff6daea4e3d4e1ba8f8907311c9b501e73128c4`
- `shots/` (15 refined PNG/PPMs), `shots-baseline/`, `acceptance-gui/` (LavEmu native LCD captures + keypad injection captures)

## 4. Short Owner-Operated Commands (fish)

```fish
cd /home/armevox/linux-mt6261
set G6 build/out/lavos-persistent-gui/lavos-gfh-gui-v6-0x00a000.bin
set P build/out/lavos-persistent/lavos-gfh-0x00a000.bin
sha256sum $G6
cp $G6 $P
python3 tools/lavflash.py
```

Inside `LavFlash`: press **`F`**, type **`FLASH`**, and verify readback SHA-256 matches `d706022bd094cd1ebd2360ddce939a946e2ea6cf5fbb802e680060ca2b6c1613`.
