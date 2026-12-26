# LavOS — Stage 3 Completion & Physical Acceptance Ledger

Updated: 2026-12-26
Starting commit: `7501919` (tag: `lavos-stage3`)
Branch: `main`
Canonical Stage 3 configuration: **`configs/mt6261_usb_dev_stage3_defconfig`**

## Part A — Acceptance Gates

| Gate | Status | Verified Evidence |
|---|---|---|
| **GATE 1 — BusyBox 1.36.1** | `EMULATOR_VALIDATED` | Non-interactive [build_busybox_nommu.sh](file:///home/armevox/linux-mt6261/tools/mt6261/toolchain/build_busybox_nommu.sh) (`212,236` B `bFLT v4`, `36` applets, `1,431` relocs, `bad relocs: 0`, `audit_bflt.py: PASS`). Executed off SD ROMFS in LavEmu: `echo` (`BB-ECHO-OK`, `rc=0`), `uname -a` (`armv5tejl`, `rc=0`), `ls /mnt/bin` (`rc=0`), `hush -c` (parsed & dispatched), `no_such_applet` (`applet not found`, `rc=127`). |
| **GATE 2 — Root filesystem** | `EMULATOR_VALIDATED` | `build/out/lavos-rootfs-sd.img` (`264,192` B ROMFS, `sha256=4962832fc9c38bd4…`) mounted ro at `/mnt`; `lavinit` (`10,528` B) -> `vfork()+execve()` -> `lavsh`, `busybox`, `lxf1_probe`, `lavvm_demo` all loaded directly off SD (`cmd17=821`). |
| **GATE 3 — LXF1 target runtime** | `EMULATOR_VALIDATED` | `LXF1-3C: PASS` (`rc=0` off SD ROMFS): empty file commit, multi-chunk binary w/ embedded zeros, bad CRC rejected & cleaned, duplicate seq rejected & cleaned. |
| **GATE 4 — LavVM target runtime** | `EMULATOR_VALIDATED` | `LAVVM-3E: PASS` (`rc=0` off SD ROMFS): `cache=1216B evictions=8 writebacks=6 reads=12 writes=6` (16 KiB backing file over 1 KiB cache, bounds check, sync, exact readback). |
| **GATE 5 — Virtual writable SD** | `HOST_VALIDATED` | [test_virtual_ext2_rw.py](file:///home/armevox/linux-mt6261/tools/mt6261/test_virtual_ext2_rw.py) `PASS`: RO rejection, `CMD24` write/sync/reopen persistence on disposable ext2 image, out-of-bounds & wrong-length rejection. Physical SD remains strictly read-only. |
| **GATE 6 — Virtual persistent boot** | `HOST_VALIDATED` | GFH scan/audit, flash-layout validator, virtual NOR installer, overlay/rollback/interruption tests, and `6/6` SYSRAM `stage-boot --selftest` passing. Physical NOR writes NOT authorized. |
| **GATE 7 — Physical hardware (Part B)** | `HARDWARE_PENDING` | Phone detected in BootROM (`0e8d:0003`). Audited RAM-only `mt6261-usb-dev-stage3` ready for LavFlash (`P3-001`..`P3-009`). |
| **GATE 8 — Repository & evidence** | `IN_PROGRESS` | 8 untracked `userspace/lavxfer/test_*` binaries added to `.gitignore`. Will finalize commit/tag after Part B. |

## Measured Emulator Memory (Actual Linux 3.18.140 Guest, `mt6261-parta-acceptance`)

| Boot / Workload Boundary | `MemTotal` | `MemFree` | `MemAvailable` | `Buffers` |
|---|---:|---:|---:|---:|
| Kernel boot (`PARTA: mem_boot`) | `2,400 kB` | `1,672 kB` | `1,464 kB` | `0 kB` |
| SD ROMFS mounted (`PARTA: mem_mounted`) | `2,400 kB` | `1,660 kB` | `1,452 kB` | `4 kB` |
| After BusyBox (`echo`/`uname`/`ls`/`hush`/`bad`) | `2,400 kB` | `1,340 kB` | `1,304 kB` | `192 kB` |
| After LXF1 target probe | `2,400 kB` | `1,312 kB` | `1,316 kB` | `204 kB` |
| After LavVM target probe | `2,400 kB` | `1,272 kB` | **`1,296 kB`** | `220 kB` |

Measured post-BusyBox + LXF1 + LavVM Stage 4 headroom (before framebuffer): **`~1.26 MiB` `MemAvailable`** (`~1.22 MiB` after 1× `40 KiB` RGB565 framebuffer).

## Key Root-Cause Fix (Part A)

- **`lavos_crt0.S` (`mov r2, sp` → `ldr r2, [sp]`)**: Linux `fs/binfmt_flat.c` `create_flat_tables()` pushes `[argc, argv_ptr, envp_ptr]`, not `[argc, argv[0], ...]`. Dereferencing `[sp]` fixed `argv` across **all** `bFLT` binaries, immediately bringing up BusyBox 1.36.1 applet dispatch (`echo`, `uname`, `ls`, `hush`, `no_such_applet`).
