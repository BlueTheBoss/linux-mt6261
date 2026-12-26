# LavOS — Stage 3 Completion & Physical Hardware Acceptance Ledger

Updated: 2026-12-26
Starting commit: `7501919` (tag: `lavos-stage3`)
Part A commit: `b570cec`
Branch: `main`
Canonical Stage 3 configuration: **`configs/mt6261_usb_dev_stage3_defconfig`**

## Final Acceptance Gates

| Gate | Status | Verified Evidence |
|---|---|---|
| **GATE 1 — BusyBox 1.36.1** | `EMULATOR_VALIDATED` | Non-interactive [build_busybox_nommu.sh](file:///home/armevox/linux-mt6261/tools/mt6261/toolchain/build_busybox_nommu.sh) (`212,236` B `bFLT v4`, `36` applets, `1,431` relocs, `bad relocs: 0`, `audit_bflt.py: PASS`). Executed off SD ROMFS in LavEmu: `echo` (`BB-ECHO-OK`, `rc=0`), `uname -a` (`armv5tejl`, `rc=0`), `ls /mnt/bin` (`rc=0`), `hush -c` (parsed & dispatched), `no_such_applet` (`applet not found`, `rc=127`). |
| **GATE 2 — Root filesystem** | `EMULATOR_VALIDATED` | `build/out/lavos-rootfs-sd.img` (`264,192` B ROMFS, `sha256=4962832fc9c38bd4…`) mounted ro at `/mnt`; `lavinit` -> `vfork()+execve()` -> `lavsh`, `busybox`, `lxf1_probe`, `lavvm_demo` loaded directly off SD (`cmd17=821`). |
| **GATE 3 — LXF1 target runtime** | `EMULATOR_VALIDATED` | `LXF1-3C: PASS` (`rc=0` off SD ROMFS): empty file commit, multi-chunk binary w/ embedded zeros, bad CRC rejected & cleaned, duplicate seq rejected & cleaned. |
| **GATE 4 — LavVM target runtime** | `EMULATOR_VALIDATED` | `LAVVM-3E: PASS` (`rc=0` off SD ROMFS): `cache=1216B evictions=8 writebacks=6 reads=12 writes=6` (16 KiB backing file over 1 KiB cache, bounds check, sync, exact readback). |
| **GATE 5 — Virtual writable SD** | `HOST_VALIDATED` | [test_virtual_ext2_rw.py](file:///home/armevox/linux-mt6261/tools/mt6261/test_virtual_ext2_rw.py) `PASS`: RO rejection, `CMD24` write/sync/reopen persistence on disposable ext2 image, out-of-bounds & wrong-length rejection. Physical SD remains strictly read-only. |
| **GATE 6 — Virtual persistent boot** | `HOST_VALIDATED` | GFH scan/audit, flash-layout validator, virtual NOR installer, overlay/rollback/interruption tests, and `6/6` SYSRAM `stage-boot --selftest` passing. Physical NOR writes NOT authorized. |
| **GATE 7 — Physical hardware (Part B)** | **`HARDWARE_VERIFIED`** (RAM-only `b7479550…`) | Live `lavinit` + `lavsh` C/`uClibc-ng` shell over USB gadget (`0525:a4a6`): `help`, `uname`, `pwd`, `ls /`, `ls /dev` (`mmcblk0`, `mmcblk0p1`, `fb0`, `input`, `ttyGS0`), `meminfo`, `uptime 181.41 s`, `interrupts` (`Err: 0`), `dmesg`, `echo STAGE3-PHYSICAL-OK`, LavBoot LCD boot logs. Fixed `lavsh.c` LED path (`mt6261-kpled` → `lavos:keypad`) after physical catch. |
| **GATE 8 — Repository & evidence** | `HOST_VALIDATED` | `18/18` quick acceptance suites PASS, clean `main`, pushed to `origin/main`. |

## Measured Physical vs Emulator Memory (`mt6261-usb-dev-stage3`)

| Metric | Physical (`b7479550…`, `lavos#`) | LavEmu (`mt6261-parta-acceptance`, post-ROMFS/BB/LXF1/LavVM) |
|---|---:|---:|
| `MemTotal` | **`2,400 kB`** | `2,400 kB` |
| `MemFree` | **`1,712 kB`** | `1,272 kB` (with `220 kB` `Buffers`) |
| `MemAvailable` | **`1,508 kB`** | `1,296 kB` |
| `Slab` | **`456 kB`** (`SReclaimable 40`, `SUnreclaim 416`) | `540 kB` (SD-native baseline) |
| `KernelStack` | **`152 kB`** | `144 kB` |
| `Interrupts` | `gpt1: 18,246`, `usb: 564`, **`Err: 0`** | — |
| `Uptime` | `181.41 s` (`174.29 s` idle) | — |

Measured physical Stage 4 headroom (before 1× `40 KiB` RGB565 framebuffer): **`1,508 KiB` `MemAvailable`** (`~1,468 KiB` after 1× framebuffer).

## Key Root-Cause Fixes in This Campaign

1. **`lavos_crt0.S` (`mov r2, sp` → `ldr r2, [sp]`)**: Linux `fs/binfmt_flat.c` `create_flat_tables()` pushes `[argc, argv_ptr, envp_ptr]`; dereferencing `[sp]` fixed `argv` across all `bFLT` binaries and unblocked BusyBox 1.36.1 applet dispatch.
2. **`lavsh.c` (`mt6261-kpled` → `lavos:keypad`)**: Caught by physical Part B test (`ledon`/`ledoff` silently failed because the registered `led_classdev` name is `lavos:keypad`, matching `serial_init.S`). Fixed with explicit error message on `open()` failure.

## Physical Artifact Tested (`P3-001`..`P3-009`)

- `build/out/mt6261-usb-dev-stage3/arch/arm/boot/Image`: `1,591,648` B, SHA-256 `b747955092257274c23af52d2b06e5aacdfe4f65121b2f8ab94c65706c0a0754` (`HARDWARE_VERIFIED` RAM-only)
- `build/out/mt6261-usb-dev-stage3/handoff/stage.bin`: `556` B, SHA-256 `2efb47bbc62f2abb96b8b22c9c7908c0f77d4d947cd2cfafd5911c1394abe9f3`
- `build/out/mt6261-usb-dev-stage3/handoff/staged-image.bin`: `1,591,664` B, SHA-256 `133539bc9fd6ce462aa1d8d8d563e84ccc77be61d5b21f3225648cc2a6705393`, CRC32 `f58b9f24`

## Deferred / Out of Scope

- Physical SD writes, formatting, repartitioning, and physical NOR erase/program/persistent installation (`NOT AUTHORIZED`).
- Physical BusyBox/LXF1/LavVM interactive execution over a read-only SD ROMFS card (emulator validated; physical card unmodified).
- Re-test `ledon`/`ledoff` on next `lavsh` rebuild with `lavos:keypad` path fix (`HARDWARE_PENDING`).
- External AHB cache coherency, kernel XIP, PTY-enabled SLOB `pty_init`, RTC calendar writes, keypad `1+2` rollover, audio PCM DSP.
