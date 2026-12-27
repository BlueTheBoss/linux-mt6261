# LCD-RUN-03 — Physical LCD Benchmark & Rectangular IOCTL Guide (`OPT-07`)

Date: 2026-12-27  
Scope: **RAM-boot first** (preserves working persistent RAM-copy installation `48debaf` / `206fadbc…`).

## Candidate Artifacts
| Artifact | Size (B) | Purpose |
|---|---:|---|
| `build/out/mt6261-stage0-3-minimal-recovery/arch/arm/boot/Image` | `1,599,840` | Optimized burst PIO (`patches/0044`) + rectangular `ioctl` (`patches/0046`) |
| `build/out/userspace/fb_rect_test.bflt` | `16,980` | Verifies interior, edge, OOB (`EINVAL`), and zero-size (`EINVAL`) `MT6261_FB_IOCTL_FLUSH_RECT` |
| `build/out/userspace/lavfb_bench.bflt` | `18,268` | Measures `full_frame` (`40,960 B`), `dirty_10rows` (`2,560 B`), `dirty_1row` (`256 B`) via `CLOCK_MONOTONIC` |
| `build/out/lavos-persistent/lavos-gfh-0x00a000.bin` | `1,601,728` | Optional persistent burst-PIO image (`845d2ad1…`), only after RAM-boot verification |

## `fish` Commands (RAM-Boot Test)
```fish
cd /home/armevox/linux-mt6261
python3 tools/lavflash.py
```
1. Select the candidate `mt6261-stage0-3-minimal-recovery` image and press **`B`** (RAM boot).
2. Observe LavBoot printk rendering speed on the physical `128×160` screen compared to the old per-byte `LCD_SIF_CS` baseline.
3. Once connected, run `fbt` / `fbr` / `fbg` / `fbb` or execute `fb_rect_test` / `lavfb_bench` when packaged.
4. Record `full_frame` `xfer_us` (target: `< 100 ms`, preferred `33–50 ms`; XTAL `26 MHz` bus ceiling `~31.5 ms`).
