# LavOS — Stage 3: Linux System Foundations Ledger

Updated: 2026-12-26
Starting commit: `34e61a4` (annotated tag: `lavos-pre-stage3`)
Branch: `main`
Canonical Stage 3 configuration: **`configs/mt6261_usb_dev_stage3_defconfig`**
Fallback configurations preserved: `configs/mt6261_usb_dev_sd_native_defconfig`, `configs/mt6261_usb_dev_led_defconfig`, `configs/mt6261_usb_dev_integrated_defconfig`

## Milestone Matrix

| Milestone | Scope | State | Notes |
|---|---|---|---|
| **Stage 3A** | Filesystem foundation | `EMULATOR_VALIDATED` | ROMFS selected (`+8.0 KiB` Image, `+8 KiB` mount RAM); `FS-PROBE-3A: PASS` on actual Linux guest `/dev/mmcblk0p1`. |
| **Stage 3B** | NOMMU userspace toolchain | `EMULATOR_VALIDATED` | Non-PIC `uClibc-ng 1.0.50` + `lavos_crt0.S` + `elf2bflt.py` + `lavos-cc`; `LIBC-3B: PASS` as PID 1 (`19,856` B bFLT, `117` relocs). |
| **Stage 3C** | Native Linux userspace | `EMULATOR_VALIDATED` | Native C PID 1 `lavinit.bflt` (`10,528` B), interactive `lavsh.bflt` (`14,520` B), LXF1 target stack (`26,612` B). BusyBox 1.36.1 build deferred (`oldconfig` interactive prompt; config preserved). |
| **Stage 3D** | Storage and root filesystem | `EMULATOR_VALIDATED` | Deterministic SD ROMFS rootfs (`build/out/lavos-rootfs-sd.img`, `57,344` B ROMFS) mounted ro at `/mnt`; `execve("/mnt/bin/lavsh")` verified (`cmd17=41`). Physical SD remains read-only. |
| **Stage 3E** | Optimization & hardware completion | `HOST_VALIDATED` | Memory budget, SLAB-vs-SLOB decision, target `lavvm_demo.bflt` (`13,888` B), cache/XIP/RTC/keypad/battery/audio notes in `docs/STAGE3_MEMORY_BUDGET.md`. |
| **Stage 3F** | Persistent boot & recovery | `HOST_VALIDATED` | Virtual NOR/SFI/installer/recovery tests passing; `docs/STAGE3_PERSISTENT_BOOT_READINESS.md` written. Physical NOR writes NOT authorized. |

## Acceptance Gates

| Gate | Status | Evidence |
|---|---|---|
| GATE A — Filesystem foundation | `EMULATOR_VALIDATED` | `docs/STAGE3_FILESYSTEMS.md`; `FS-PROBE-3A: PASS` (`60,006,278` insts, `79.403 s`). |
| GATE B — Toolchain | `EMULATOR_VALIDATED` | `LIBC-3B: PASS` (`50,006,087` insts, `72.705 s`). |
| GATE C — Userspace | `EMULATOR_VALIDATED` (native `lavinit`/`lavsh`/`lxf1`; BusyBox `DEFERRED`) | `LAVINIT-3C` + `LAVSH-3C` verified; `test_lavxfer_target.bflt` cross-compiled & audited. |
| GATE D — Storage & rootfs | `EMULATOR_VALIDATED` (physical write `HARDWARE_PENDING`) | `stage3d-sd-rootfs-boot.json`: `passed=True`, `cmd17=41`, `72.132 s`. `docs/STAGE3_PHYSICAL_SD_WRITE_READINESS.md`. |
| GATE E — Optimization | `HOST_VALIDATED` | `docs/STAGE3_MEMORY_BUDGET.md`; `lavvm_demo.bflt` (`13,888` B, audited PASS). |
| GATE F — Persistent boot | `HOST_VALIDATED` (physical NOR `NOT AUTHORIZED`) | `docs/STAGE3_PERSISTENT_BOOT_READINESS.md`; `test_virtual_nor_install`, `test_flash_layout_audit`, `test_gfh_audit`, `test_gfh_scan` all PASS. |
| GATE G — Integrated regression | `HOST_VALIDATED` | `tools/lavos_acceptance.py --mode quick`: **`18/18` suites PASS** (`12.55 s`). Physical RAM-only boot of `mt6261-usb-dev-stage3` remains `HARDWARE_PENDING`. |
| GATE H — Repository & docs | `HOST_VALIDATED` | Clean `main`, annotated tag `lavos-stage3`, pushed to `origin`. |

## Final Artifact Hashes (SHA-256)

| Artifact | Size (B) | SHA-256 | Physical Status |
|---|---:|---|---|
| `build/out/mt6261-usb-dev-stage3/arch/arm/boot/Image` | `1,591,648` | `cdbb4cce614a624ed6630e2f36b7e2658c1201d79a6d2c2372f2cc19ebfde6d5` | `HARDWARE_PENDING` |
| `build/out/lavos-rootfs-sd.img` | `1,048,576` (`57,344` ROMFS) | `26bed77eb4e9a2ba953fdb22d06bbf9f240abd1f8142882c1d48101ede0bbfe8` | `EMULATOR_VALIDATED` |
| `build/out/lavinit.bflt` | `10,528` | `18333bb43a2cee1e24b427775cbe3c19bae09708023431f3a616cbdf0d51d6c5` | `EMULATOR_VALIDATED` |
| `build/out/lavsh.bflt` | `14,520` | `dcd3041c329959b6084f6aa6abe4f7d4110dda670f478534914c13d24bd88ae1` | `EMULATOR_VALIDATED` |
| `build/out/lavvm_demo.bflt` | `13,888` | `8ffccbd93aa8dfd14014f76ce130362fb7210cbc18879e07fc0ea838a00a0e76` | `HOST_VALIDATED` |
| `build/out/test_lavxfer_target.bflt` | `26,612` | `c7855e9fbfdd50ffa0077da1c3adcffeb4454f9a5b3980478b3250a41cc23fec` | `HOST_VALIDATED` |

Preserved physically verified reference hashes (untouched):
- `SD-002` `mt6261-usb-dev-sd-native` `Image`: `8bb9e8ed87216df391ab7dd104ac280e16a758463a34aff2c28835d20ec0ef6f` (`HARDWARE_VERIFIED`)
- `LED-001` `mt6261-usb-dev-led` `Image`: `5dbaa08b6c6136e521b62c73c23baf7a4a545d0512efb8fda2c668987c735297` (`HARDWARE_VERIFIED`)

## Remaining Blockers & Deferred Items

- BusyBox 1.36.1 static NOMMU build (`configs/busybox_mt6261_nommu_defconfig` saved; interrupted on interactive `oldconfig` prompt — non-blocking because native `lavinit` + `lavsh` are working and much smaller).
- Physical RAM-only boot of `mt6261-usb-dev-stage3` (`HARDWARE_PENDING`; USB gadget `0525:a4a6` stayed undisturbed).
- Physical SD write support, formatting, physical NOR erase/program, and persistent installation (`NOT AUTHORIZED` in Stage 3).
- External AHB cache coherency, kernel XIP, PTY-enabled SLOB `pty_init`, RTC calendar writes, keypad `1+2` rollover, audio PCM DSP.
