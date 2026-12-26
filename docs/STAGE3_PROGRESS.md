# LavOS — Stage 3: Linux System Foundations Ledger

Started: 2026-12-26
Starting commit: `34e61a4` (annotated tag: `lavos-pre-stage3`)
Branch: `main`
Canonical starting configuration: `configs/mt6261_usb_dev_sd_native_defconfig`

## Milestone Matrix

| Milestone | Scope | State | Notes |
|---|---|---|---|
| **Stage 3A** | Filesystem foundation | `EMULATOR_VALIDATED` | ROMFS selected (`+8.0 KiB` Image, `+8 KiB` mount RAM); `FS-PROBE-3A: PASS` on actual Linux guest `/dev/mmcblk0p1`. |
| **Stage 3B** | NOMMU userspace toolchain | `EMULATOR_VALIDATED` | Non-PIC `uClibc-ng 1.0.50` + `elf2bflt.py` + `lavos_crt0.S` + `lavos-cc`; `LIBC-3B: PASS` as PID 1 (`19,856` B bFLT, `117` relocs). |
| **Stage 3C** | Native Linux userspace | `IN_PROGRESS` | `busybox_mt6261_nommu_defconfig` configured (`hush`, `init`, coreutils); building target userspace + LXF1 receiver. |
| **Stage 3D** | Storage and root filesystem | `TODO` | Reproducible rootfs, SD-backed guest boot, virtual SD writes, physical-write readiness. |
| **Stage 3E** | Optimization & hardware completion | `TODO` | Memory budget, kernel audit, SLOB/PTY, LavVM target, cache/XIP/RTC/keypad/LCD/battery notes. |
| **Stage 3F** | Persistent boot & recovery | `TODO` | Flash layout, virtual cold boot, virtual installer, recovery tests, readiness doc. |

## Task Ledger

| ID | Task | State | Evidence / Notes |
|---|---|---|---|
| 3A.1 | Physical baseline audit (`07dce19c…` vs `8bb9e8ed…`) | `HARDWARE_PENDING` | USB gadget (`0525:a4a6`) attached on host; preserved undisturbed. |
| 3A.2 | Consolidated acceptance runner v2 (`quick`/`emulator`/`frontend`/`physical`) | `IMPLEMENTED` | `tools/lavos_acceptance.py` updated. |
| 3A.3 | Pure-Python deterministic ROMFS v1 builder (`mkromfs.py`) | `HOST_VALIDATED` | `tools/mt6261/test_mkromfs.py` `2/2` PASS. |
| 3A.4 | Synthetic MBR FS fixtures (`romfs`, `ext2`, `vfat`) | `HOST_VALIDATED` | `build/out/fs-fixture-{romfs,ext2,vfat}.img` + SHA-256 manifests. |
| 3A.5 | Kernel FS evaluation (`romfs`, `ext2`, `vfat`, `squashfs`) | `HOST_VALIDATED` | Exact sizes recorded in `docs/STAGE3_FILESYSTEMS.md`; ROMFS selected (`+8,224 B` Image). |
| 3A.6 | Guest read-only mount + file verification in LavEmu | `EMULATOR_VALIDATED` | `FS-PROBE-3A: PASS` (`60,006,278` insts, `79.403 s`), exact 9,000 B + `lseek(513)` + `getdents64` + `ENOENT` + `umount2`. |
| 3B.1 | Reproducible non-PIC `uClibc-ng 1.0.50` NOMMU toolchain | `HOST_VALIDATED` | `tools/mt6261/toolchain/build_nommu_toolchain.sh` + `configs/uclibc_mt6261_nommu_defconfig` (`DOPIC=n`, `UCLIBC_FORMAT_FLAT=y`, Linux 3.18.140 headers). |
| 3B.2 | Pure-Python `elf2bflt.py` + `bflt.ld` + `lavos_crt0.S` + `audit_bflt.py` | `HOST_VALIDATED` | Big-endian reloc slots, `.init`/`.fini` in `.text`, `bx lr` stubs; `test_elf2bflt.py` `2/2`, `test_audit_bflt.py` `2/2` PASS. |
| 3B.3 | C/`uClibc-ng` `libc_smoke.bflt` as PID 1 in LavEmu | `EMULATOR_VALIDATED` | `LIBC-3B: PASS` (`50,006,087` insts, `72.705 s`): `argc/argv`, `envp`, `snprintf`, `malloc/realloc/free`, `errno ENOENT`, `stat`, `open/read/lseek/close`, `clock_gettime`, `vfork/waitpid exit=42`. |
| 3B.4 | NOMMU Application ABI documentation | `HOST_VALIDATED` | `docs/userspace/APPLICATION_ABI.md`. |
