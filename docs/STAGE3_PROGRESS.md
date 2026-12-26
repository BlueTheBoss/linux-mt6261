# LavOS — Stage 3: Linux System Foundations Ledger

Started: 2026-12-26
Starting commit: `34e61a4` (annotated tag: `lavos-pre-stage3`)
Branch: `main`
Canonical starting configuration: `configs/mt6261_usb_dev_sd_native_defconfig`

## Milestone Matrix

| Milestone | Scope | State | Notes |
|---|---|---|---|
| **Stage 3A** | Filesystem foundation | `EMULATOR_VALIDATED` | ROMFS selected (`+8.0 KiB` Image, `+8 KiB` mount RAM); `FS-PROBE-3A: PASS` on actual Linux guest `/dev/mmcblk0p1`. |
| **Stage 3B** | NOMMU userspace toolchain | `IN_PROGRESS` | Buildroot 2025.02.21 NOMMU defconfig/script, `APPLICATION_ABI.md`, and `audit_bflt.py` (`2/2` PASS) ready. |
| **Stage 3C** | Native Linux userspace | `TODO` | Minimal BusyBox, interactive shell, PID 1 init, LXF1 target receiver. |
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
| 3B.1 | Reproducible Buildroot 2025.02.21 NOMMU recipe | `IMPLEMENTED` | `configs/buildroot_mt6261_nommu_defconfig` + `tools/mt6261/toolchain/build_buildroot_nommu.sh`. |
| 3B.2 | bFLT v4 executable auditor | `HOST_VALIDATED` | `tools/mt6261/audit_bflt.py` + `test_audit_bflt.py` (`2/2` PASS); audited `fs_probe` & `serial_init`. |
| 3B.3 | NOMMU Application ABI documentation | `IMPLEMENTED` | `docs/userspace/APPLICATION_ABI.md`. |
