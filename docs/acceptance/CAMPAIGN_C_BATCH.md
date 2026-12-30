# Campaign C — Owner-Operated Hardware Acceptance Batch

Updated: 2026-12-30  
Classification: **`HARDWARE_PENDING` (RAM-boot first; do NOT overwrite existing recovery/v5/v6 images)**

Machine-readable manifest: [`docs/acceptance/campaign_c_manifest.json`](campaign_c_manifest.json)

## 1. Prerequisites & Safety
- Keep your existing known-good recovery image and verified private handset backup untouched.
- **No physical SD writes** are part of this batch (existing 32 GB card must not be modified).
- Verify your exact artifact hashes against `docs/acceptance/campaign_c_manifest.json` before booting.

## 2. Exact `fish` Commands

### Step A — Verify artifact hashes
```fish
sha256sum build/out/mt6261-lavos-gui-dev/arch/arm/boot/Image \
          build/out/mt6261-lavos-gui-dev/gui-userspace/lavshell.bflt \
          build/out/campaign-a/profile-D/arch/arm/boot/xipImage \
          build/out/lavshell-pic-xip.bflt \
          build/out/campaign-a/latest-app.romfs
```

### Step B — Launch `LavFlash` (reversible RAM boot first)
```fish
python3 tools/lavflash.py
```

### Step C — 180-second host-correlated timing capture (`C01`)
Once USB gadget serial (`0525:a4a6`) enumerates on `/dev/ttyACM0`:
```fish
python3 tools/mt6261/capture_timing.py /dev/ttyACM0 \
    --command "/bin/lavtime 180" \
    --timeout 240 \
    --json build/out/timing-hw.json
```

### Step D — Memory & recovery check over serial (`C03` / `C04`)
In the USB serial console (`/bin/lavsh`):
```sh
cat /proc/meminfo
cat /proc/mt6261-timing
cat /proc/interrupts
```

## 3. Expected Observations & Root-Cause Decision Table

| Observation | Interpretation |
|---|---|
| `host_minus_guest_monotonic_ns` within ~1–2% of `0` over 180 s, `gpt4_wraps_observed=1` | GPT4 nominal `26,041,000 Hz` rate is accurate (expected 32-bit wrap ≈ **164.93 s**) |
| `host_minus_guest_monotonic_ns` far from `0`, `gpt4_wraps_observed != 1` | Actual GPT4 input frequency differs from `26,041,000 Hz` |
| `CLOCK_MONOTONIC` matches host, `RTC` date jumps | Defect is isolated to RTC calendar interpretation/register decoding |
| `CLOCK_MONOTONIC` matches host, `GPT1` IRQ delta ≠ `~18,000` (at `HZ=100`) | Defect is in GPT1 prescaler/match rate (`GPT1_DAT`) |
| Keypad press → visible LCD update on `Home` / `Clock` | Target **< 100 ms**; record any `1+2` simultaneous rollover (`2+4` previously reported) |
| Opening `Files`, `Terminal`, `Notes`, `Clock`, `Settings`, `Procs` | No crash, no hang, `MemFree` returns after exit |

## 4. Candidate NOR Budget (`0x00A000..0x1FC000` = `1,992 KiB`)
- `xip_boot_stub`: `0x00a5b0` (`328 B` ≤ `512 B`)
- `Profile D xipImage`: `0x00a7b0` (`1,209,572 B`, **`389,996 B` headroom** before `app.romfs`)
- `latest-app.romfs` (`lavshell-pic-xip.bflt`): `0x191000` (**`227 KiB` headroom** before `0x1fc000`)
- `protected_overlap`: `false`

> **Note:** Physical GFH wrapping is done locally using your private handset backup via `tools/mt6261/build_persistent_gfh.py`. Do not flash persistently until the RAM-boot timing capture passes.
