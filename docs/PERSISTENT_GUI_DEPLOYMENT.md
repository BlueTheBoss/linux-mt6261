# LavOS Unified Persistent GUI Deployment Candidate

> [!IMPORTANT]
> **Classification**: **Experimental persistent GUI development candidate** (NOT a production release). Physical hardware flashing must be performed by the owner using the guarded LavFlash workflow after verifying their local 4 MiB NOR backup.

## 1. Branch & Recovery Summary

| Item | Value |
|---|---|
| Codex recovery checkpoint | `recovery/codex-takeover` (`306dd65`, 83 files / 12,842 insertions preserved) |
| Stage 4–5 GUI branch | `stage4/gui` (`2016c68`, preserved intact) |
| Unified integration branch | `integration/lavos-unified` (clean `ort` merge, 0 conflicts) |
| Upstream base | `main` (`da31cc7`, preserved intact) |

## 2. Persistent GUI Artifact Manifest

| Property | Value |
|---|---|
| Persistent GFH artifact | `build/out/lavos-persistent-gui/lavos-gfh-gui-0x00a000.bin` |
| Persistent artifact SHA-256 | `ed2cbaa2ff7c07f094a9181a973bce6baf2ed78c1e7c80c9fcba1559ce92a652` |
| Persistent manifest | `build/out/lavos-persistent-gui/lavos-gfh-gui-0x00a000.json` |
| Embedded Linux Image | `/home/armevox/linux-mt6261-gui/build/out/mt6261-gui-dev/arch/arm/boot/Image` |
| Image SHA-256 | `01fe6a98778af9c308b717332531243dd39c1ec99887e57d08321cce1c0cc1ed` |
| Embedded `lavshell.bflt` | `324,808` B — SHA-256 `c1257a42efa29add652e3c1efaeae8c9b627b51f6b395fc9e81af70fc40dc6e3` |
| Embedded `gui_run_init.bflt` | `21,396` B — SHA-256 `cc4fc2e720f50d362ffe746cdd2452f00c0bdd5845bfbc73cc9987df7522205c` |
| Cold boot stub | `build/out/lavos-persistent/nor_boot_stub.bin` (`432` B, 16-retry `RTC_BBPU` latch) |
| GFH entry address | `0x1000A5B0` (`268477872`), ARM branch `0xEA000006` |
| `lavflash.core.inspect_persistent_gfh()` | **PASS** |

## 3. Exact Reviewed NOR Flash Budget (`0x00A000..0x1FC000`)

| Region / Field | Value |
|---|---|
| Protected bootloader | `0x000000–0x00A000` (**UNTOUCHED**) |
| Reviewed LavOS slot | `0x00A000–0x1FC000` (`2,039,808` B = `1,992.0 KiB`) |
| Persistent GUI payload | `1,218,848` B (`1,190.3 KiB`) |
| Payload end | `0x133920` |
| Erase-rounded length (4 KiB) | `1,220,608` B (`1,192.0 KiB`) |
| Erase-rounded end | `0x134000` |
| **Remaining headroom below `0x1FC000`** | **`819,200` B (`800.0 KiB`)** |
| Protected settings pool | `0x1FC000–0x200000` (**UNTOUCHED**) |
| Preserved PSL/FTL/NVRAM | `0x200000–0x400000` (**UNTOUCHED**) |

> [!NOTE]
> The persistent image embeds `gui_run_init.bflt`, `lavshell.bflt` (10 apps + LVGL 8.3.11 + 16-byte ARM32 evdev fix), and `/apps/hello_lavos/manifest.kv` inside the kernel's initramfs. They are **not** double-counted.

## 4. Exact Owner-Operated Commands (fish)

```fish
cd /home/armevox/linux-mt6261

# 1. Verify the persistent GUI GFH container before flashing
env PYTHONPATH=tools python3 -c "from pathlib import Path; from lavflash import core; print(core.inspect_persistent_gfh(Path('build/out/lavos-persistent-gui/lavos-gfh-gui-0x00a000.bin')))"

# 2. Launch LavFlash pointing at the persistent GUI candidate
python3 tools/lavflash.py

# In LavFlash:
#   - Press R first if you need a fresh 2-pass verified 4 MiB NOR backup.
#   - Press F to flash build/out/lavos-persistent-gui/lavos-gfh-gui-0x00a000.bin
#     into 0x00A000..0x1FC000 (requires typing FLASH and verifies readback SHA-256).
#   - Alternatively, to copy it to the default slot path first:
#       cp build/out/lavos-persistent/lavos-gfh-0x00a000.bin build/out/lavos-persistent/lavos-gfh-0x00a000.recovery.bak
#       cp build/out/lavos-persistent-gui/lavos-gfh-gui-0x00a000.bin build/out/lavos-persistent/lavos-gfh-0x00a000.bin
```

## 5. First Physical GUI Acceptance Checklist

1. **Cold boot**: Disconnect USB, power on normally — confirm Linux boots without host RAM injection.
2. **LavShell home screen**: Confirm Modern Monochrome Brutalist Home renders (`Files`, `Terminal`, `System`, `Settings`, `APPS`, `LOCK`, dashed `--` battery).
3. **Orientation & RGB565**: Confirm upright 128×160 orientation and crisp black/white monochrome contrast (no red/blue swap or garbled stripes).
4. **Font readability**: Confirm clock, tile labels, and soft keys are legible on the physical panel.
5. **Keypad navigation**: Press `RIGHT`, `DOWN`, `LEFT`, `UP`, `F1` (`Apps` launcher), `OK` (open an app), `F2` (`BACK`).
6. **App spot-check**: Open `System` (real MT6261 `MemAvailable`, `MemFree`, `Kernel`, `Uptime`), `Calc`, `Clock` (stopwatch), and `Settings → Appearance → Paper theme`.
7. **USB diagnostics**: Verify USB gadget serial enumerates cleanly while GUI is running.
8. **Recovery**: Keep `build/out/lavos-persistent/lavos-gfh-0x00a000.recovery.bak` (`1,601,728` B recovery image) and verified 4 MiB NOR backup available.
