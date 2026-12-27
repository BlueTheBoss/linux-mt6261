# LavOS — Stage 4 Readiness & Architecture Handoff

Date: 2026-12-27  
Repository: `linux-mt6261` (`main`)  
Status: **HANDOFF DOCUMENT ONLY — Stage 4 / LVGL / GUI implementation has NOT started.**

> Every graphical interface, UX, iconography, typography and application decision in Stage 4 must follow [DESIGN_LANGUAGE.md](design/DESIGN_LANGUAGE.md) and [SVG references](design/README.md) (Modern Monochrome Brutalist identity).

---

## 1. Verified Hardware & Kernel Baseline

- **SoC / CPU:** MediaTek MT6261, ARM7EJ-S (ARMv5TEJ, cacheless, no conventional MMU/CP15).
- **Kernel:** Linux `3.18.140` NOMMU, built with `arm-none-eabi-gcc 16.2.0` + `binutils 2.47`.
- **Memory:** `4 MiB` PSRAM (`DRAM_BASE=0x00000000`, `DRAM_SIZE=0x003fb000`), `4 MiB` Winbond `0xef7016` NOR (`0x10000000`).
- **Persistent boot (`Gate I`):** **`HARDWARE_VERIFIED`** — `lavos-gfh-0x00a000.bin` (`0258908b…`, `1,601,728` B) installed in `0x00A000..0x1FC000` via LavFlash (`F`) with readback verification and `RTC_BBPU=0x430C` power latch. Cold-boots straight into Linux `3.18.140` (`lavos# `, `MemAvailable 1,472 kB`, `Err: 0`). Stock backup `50878839…` retained outside Git for rollback.
- **Display:** `128 × 160` RGB565 PIO LCD + native `/dev/fb0` (`write`/`read` only, no `mmap`, `40,960 B` framebuffer).
- **Input:** 20 individual keypad keys physically verified (`/dev/input/event0`, `mt6261-kpd`). Simultaneous `1+2` rollover anomaly remains documented.
- **LED:** Native LED class registered at `/sys/class/leds/lavos:keypad/brightness` (physically verified `ledon`/`ledoff`).
- **USB:** Native `g_serial` gadget (`0525:a4a6`), EP1 in-flight guard (`patch 0021`), sequential 100/100 physically verified (`USB-007`).
- **SD / MMC:** Physical `SD-002` read-only `SDHC` verified (`CMD0`–`CMD13`, 11× `CMD17`, `/dev/mmcblk0p1`). Physical SD remains strictly **read-only**.
- **Audio:** Independently managed by Astra in `/home/armevox/linux-mt6261-audio` (`feat/audio-dsp`). Do not merge without review.

---

## 2. Memory Budget & Contiguous Allocation Constraints

| Configuration | Image (B) | Linked RAM Span (B) | MemTotal (KiB) | MemFree (KiB) | MemAvailable (KiB) | Slab (KiB) | KernelStack (KiB) | Evidence |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| Integrated (`3c0a5c1f…`) | 1,334,464 | 1,424,052 | 2,636 | 2,136 | 1,904 | 360 | 120 | Physical |
| Stage 3 (`b7479550…`) | 1,591,648 | 1,666,136 | 2,400 | 1,712 | 1,508 | 456 | 152 | Physical |
| Native Acceptance v1 (`4c3fc9f9…`) | 1,722,720 | 1,813,624 | 2,400 | 700 | 1,252 | 504 | 152 | LavEmu (post-SD root + echo) |
| Minimal Recovery (`0c9059c3…`) | 1,599,840 | 1,690,744 | — | — | — | — | — | LavEmu (`exec_repro` 7/7) |

### Critical NOMMU Rule for Stage 4
- `fs/binfmt_flat.c:605` allocates a **single contiguous block** (`order-6` = `256 KiB` for BusyBox `212 KiB`) per `FLAT_FLAG_RAM` process instance.
- Keep the RAM initramfs minimal (`lavinit` + `lavsh` + `lavxfer_tty` ≈ `58 KiB`, saving `131,072 B` vs the full acceptance initramfs).
- **Recommended process concurrency on 4 MiB PSRAM:** 1 PID 1 (`lavinit`) + 1 lightweight shell (`lavsh`, `~30 KiB`) + 1 active foreground app (`<= 256 KiB`). Avoid 3+ concurrent BusyBox instances (e.g., `hush` + subshell + external BusyBox applet ≈ `768 KiB` contiguous `order-6` blocks).
- **Recommended Stage 4 UI buffer budget (assuming `minimal-recovery` + single foreground UI):**
  - Existing kernel `/dev/fb0` framebuffer (`40 KiB`) is **already allocated** inside kernel memory — do **not** double-count it.
  - LVGL partial draw buffer (1/10 screen, `128 × 16 × 2 B`): **`4 KiB`** (or double-buffered `8 KiB`).
  - Keep total Stage 4 UI binary + static buffers `<= 256 KiB` contiguous; use **LavVM** (`userspace/lavvm/`) for large read-only/file-backed assets (`8 MiB` verified over `4,096 B` LRU cache in LavEmu).

---

## 3. Userspace Toolchain & Storage Architecture

- **Toolchain:** `arm-none-eabi-gcc 16.2.0` + pinned Linux `3.18.140` headers + static non-PIC `uClibc-ng 1.0.50` (`tools/mt6261/toolchain/lavos-cc`) + `elf2bflt.py` (`bFLT v4`, `FLAT_FLAG_RAM`) + `lavos_crt0.S`.
- **Immutable system root:** Read-only `ROMFS` on `/dev/mmcblk0p1` (`MS_MOVE` + `chroot(".")` + `execve("/bin/lavinit", "--sd-root")`). Verified with 6/6 recovery matrix (`no-card`, `invalid-partition-table`, `invalid-romfs`, `missing-init`, `missing-shell`, `bad-init-executable`).
- **Runtime scratch:** 256 KiB-capped `tmpfs` at `/tmp` (`mode=1777`, `0 KiB` when empty).
- **Writable user data (virtual-validated only):** `ext2` selected for Gate C (`EXT2-RW-3D: PASS`, `cmd24=38`, `e2fsck -fn` clean, `debugfs` verified). Physical SD writes remain **unauthorized**.
- **Developer workflow:** `cd /home/armevox/linux-mt6261 && python3 tools/lavflash.py`.

---

## 4. Remaining Open Gates Before `lavos-stage0-3-final`

- **Gate A (physical):** RAM-only physical acceptance of `minimal-recovery` (`0c9059c3…`).
- **Gate B (guest + physical):** guest `ttyGS0` `lavxfer_tty` transfer result + physical RAM-backed transfer & USB reconnect.
- **Gate E (peripherals):** LCD printk line-wrap polish, keypad `1+2` raw matrix trace, RTC calendar semantics (read-only), battery/PMU read-only status.
- **Gate F (GUI):** visible desktop Qt acceptance (`S2-05`) blocked in headless tool env; user-side command: `python3 tools/lavemu_frontend_acceptance.py --image build/out/mt6261-stage0-3-minimal-recovery/arch/arm/boot/Image --deadline 90`.
- **Deferred / Blocked by policy or hardware evidence:** physical SD writes (`S3-13`), physical NOR writes, external AHB cache/MPU (`S3-19`), kernel/bFLT XIP (`S3-20`/`S3-21`), PTY-enabled SLOB (`S3-15`), audio DSP (`S1-13`, Astra).
