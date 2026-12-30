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

### Step C — 60-second and 180-second host-correlated timing captures (`C01`)
Once USB gadget serial (`0525:a4a6`) enumerates on `/dev/ttyACM0`:
```fish
python3 tools/mt6261/capture_timing.py /dev/ttyACM0 \
    --command "/bin/lavtime 60" \
    --timeout 100 \
    --json build/out/timing-hw-60s.json

python3 tools/mt6261/capture_timing.py /dev/ttyACM0 \
    --command "/bin/lavtime 180" \
    --timeout 240 \
    --json build/out/timing-hw-180s.json
```

The 60-second run should report no GPT4 wrap; the 180-second run should report
one if the nominal 26,041,000 Hz clock is close to the hardware rate. Each
report includes the command-write duration, whole-run host elapsed time, and
host receipt timestamps for every `LAVTIME-SAMPLE` line. The aligned sample
comparison explicitly retains USB latency, jitter and line batching as an
unadjusted residual; it does not subtract or conceal transport time. Keep both
JSON files and the serial transcripts with the image hash.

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
| 60-second report has no wrap; 180-second report has one wrap; host and guest monotonic totals agree within 1–2% | Supports the nominal GPT4 `26,041,000 Hz` rate (expected 32-bit wrap ≈ **164.93 s**); keep the measured residual and both raw logs |
| Host and guest totals disagree materially, or wrap counts differ from expectation | Investigate GPT4 input frequency, clocksource conversion, guest scheduling, USB transport residual and counter extension before changing rates |
| `sample_transport_comparison.all_guest_sample_lines_received` is false | Transfer is incomplete; do not use that run to accept clock accuracy |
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
