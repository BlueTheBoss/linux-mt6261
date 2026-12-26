# LavOS — Stage 3A: Filesystem Foundation & Selection

Date: 2026-12-26
Status: **`EMULATOR_VALIDATED`** (read-only ROMFS on native MMC guest `/dev/mmcblk0p1`)

## Kernel Overhead Comparison (Linux 3.18.140 NOMMU, `mt6261-usb-dev-sd-*`)

All four candidates were built from isolated configs inheriting `configs/mt6261_usb_dev_sd_native_defconfig`:

| Filesystem | Config | `Image` (B) | Δ `Image` | `text` (B) | `data` (B) | `bss` (B) | Δ `text+data+bss` |
|---|---|---:|---:|---:|---:|---:|---:|
| Baseline (none) | `mt6261_usb_dev_sd_native_defconfig` | `1,575,232` | `0` | `1,484,364` | `81,500` | `90,904` | `0` |
| **ROMFS** | `mt6261_usb_dev_sd_romfs_defconfig` | **`1,583,456`** | **`+8,224` (+8.0 KiB)** | `1,491,620` | `81,540` | `90,904` | **`+7,296` (+7.1 KiB)** |
| SquashFS (zlib) | `mt6261_usb_dev_sd_squashfs_defconfig` | `1,591,648` | `+16,416` (+16.0 KiB) | `1,502,616` | `81,548` | `90,904` | `+18,300` (+17.9 KiB) |
| ext2 | `mt6261_usb_dev_sd_ext2_defconfig` | `1,616,224` | `+40,992` (+40.0 KiB) | `1,521,416` | `81,532` | `90,904` | `+37,084` (+36.2 KiB) |
| VFAT (+cp437/iso8859-1) | `mt6261_usb_dev_sd_vfat_defconfig` | `1,632,832` | `+57,600` (+56.3 KiB) | `1,539,484` | `81,764` | `90,936` | `+55,416` (+54.1 KiB) |

## Selection Decision

- **Primary read-only rootfs / system volume**: **ROMFS** (`CONFIG_ROMFS_FS=y`, `CONFIG_ROMFS_ON_BLOCK=y`).
  - Smallest kernel footprint (`+8.0 KiB` Image, `+7.1 KiB` linked RAM).
  - Zero decompression buffers (unlike SquashFS zlib).
  - Supports Unix executable bits and symlinks.
  - Supports NOMMU read-only direct file mappings where available.
  - Deterministic pure-Python host generator: `tools/mt6261/mkromfs.py` (no external `genromfs` required).
- **Secondary future writable volume** (Stage 3D+): **ext2** (`+40.0 KiB` Image, `+36.2 KiB` linked RAM), only enabled in writable-storage / experimental configs once physical SD write safety is authorized.
- **VFAT** (`+56.3 KiB` Image) is not enabled in the canonical kernel to preserve PSRAM headroom.

## Actual Linux Guest Verification (`FS-PROBE-3A`)

Guest kernel: `build/out/mt6261-usb-dev-sd-romfs-probe/arch/arm/boot/Image` (`1,583,456` B, zero-relocation PIC `bFLT` `fs_probe` `3,032` B).
Fixture: `build/out/fs-fixture-romfs.img` (`1,048,576` B MBR-partitioned synthetic SD image, `sha256=0b9fd8a20276da41…`, partition 1 starting at LBA 64).
Runner: `python3 tools/mt6261/run_fs_probe_guest.py build/out/mt6261-usb-dev-sd-romfs-probe build/out/fs-fixture-romfs.img --instructions 60000000 --result build/out/stage3a-romfs-probe-report.json`

Result: **`passed=True`**, `error=None`, `79.403 s` host wall-clock, `60,006,278` instructions.
Decoded `__log_buf` transcript:
- `mmc0: new SDHC card at address 1234`
- `mmcblk0: mmc0:1234 LVEMU 1.00 MiB (ro)` / `mmcblk0: p1`
- `SD-002 mmcblk0 ro=1 sectors=2048 logical=512`
- `FS-PROBE-3A: starting`
- `mem_before`: `MemTotal: 2400 kB`, `MemFree: 1708 kB`, `MemAvailable: 1492 kB`
- `FS-PROBE-3A: mount ro OK`
- `mem_mounted`: `MemTotal: 2400 kB`, `MemFree: 1700 kB` (`-8 kB`), `MemAvailable: 1484 kB` (`-8 kB`)
- `FS-PROBE-3A: getdents64 OK`
- `FS-PROBE-3A: empty.txt EOF OK`
- `FS-PROBE-3A: hello.txt exact match OK`
- `FS-PROBE-3A: sector_span.bin 1024B + lseek(513) OK`
- `FS-PROBE-3A: block_span.bin 9000B exact match OK`
- `FS-PROBE-3A: missing file ENOENT OK`
- `mem_after_umount`: `MemTotal: 2400 kB`, `MemFree: 1700 kB`, `MemAvailable: 1488 kB` (`+4 kB` reclaimed)
- `FS-PROBE-3A: PASS`

## Note on Root Entry Bug Caught by Real Guest Execution

The initial `mkromfs.py` prototype emitted the root directory `.` entry as `ROMFH_HRD` pointing to itself, which caused an infinite hardlink loop inside Linux 3.18's `romfs_iget()`. PC sampling (`__find_get_block`, `romfs_dev_read`, `memcpy`) pinpointed the exact cause. Changing the root `.` entry to `ROMFH_DIR` (`spec = dir_offset`) resolved it immediately.

## Physical Status

- `HARDWARE_PENDING`: Physical read-only ROMFS verification requires a read-only ROMFS-formatted SD card or separate fixture; the user's physical SD card was not modified.

## C06 Campaign: Primary Root Transition Candidate

The Stage 3 baseline above only mounted ROMFS at `/mnt`. A separate C06
acceptance candidate now moves the read-only SD ROMFS mount to `/`, changes the
PID 1 process root, and executes the SD copy of LavInit. Its RAM initramfs still
contains LavInit and LavSH for failure recovery. It also tests execution of a
BusyBox applet symlink from the SD root. These results are LavEmu evidence; the
image has not been loaded on physical hardware.

- Kernel Image: 1,722,720 bytes, SHA-256
  `4c3fc9f98337e1d9404e76ca16c107c67140d0e308e3f098c79acf8e7161ac6f`.
- Kernel linked RAM span: 1,813,624 bytes. The SYSRAM stage is 556 bytes with
  SHA-256 `2efb47bbc62f2abb96b8b22c9c7908c0f77d4d947cd2cfafd5911c1394abe9f3`.
- Synthetic SD image: 1,048,576 bytes, SHA-256
  `1cdb4793a5777e6a1357fb9db071da8c3644b36cb1d0777535baa59508c3a336`.
- The actual guest changed the process root to
  `/dev/mmcblk0p1`, ROMFS, read-only, then ran `/bin/echo` through the generated
  BusyBox symlink. The command returned `exec exit=0`; the guest completed
  51,799,220 instructions in 70.731335 host seconds with no guest or USB
  integrity error and 535 virtual MSDC commands.
- An actual-guest fault matrix covers no card, invalid partition table,
  invalid ROMFS, missing init, missing shell, and an invalid init executable.
  Each case must retain the RAM root and return a usable recovery shell. The
  matrix is run against the exact Image hash above.
- Kernel/stage package audit: staged image 1,722,736 bytes, SHA-256
  `267087f8bfc8a859975f5df5e10de245304f365f12545259bca7f47fa0ea2659`;
  payload CRC32 `a8c9d188`.
- Reproduction:

  ```sh
  python3 tools/lavos_acceptance.py --mode emulator --profile rootfs-apps \
    --image build/out/mt6261-stage0-3-native-acceptance/arch/arm/boot/Image \
    --sd-image build/out/lavos-stage0-3-native-acceptance/system-rootfs-sd.img \
    --instructions 60000000 \
    --stage-build-dir build/out/mt6261-stage0-3-native-acceptance \
    --result build/out/lavos-stage0-3-c06-rootfs-apps-final.json
  ```

  Run the actual guest fault matrix with:

  ```sh
  python3 tools/mt6261/userspace/test_rootfs_recovery_guest.py \
    --image build/out/mt6261-stage0-3-native-acceptance/arch/arm/boot/Image \
    --fixture-dir build/out/lavos-stage0-3-native-acceptance/faults \
    --output-dir build/out/lavos-stage0-3-c06-recovery-matrix-final \
    --instructions 60000000
  ```

- Evidence: [guest result](evidence/STAGE0_3/rootfs/emulator-primary-root-guest.json),
  [native RAM fixture manifest](evidence/STAGE0_3/rootfs/native-acceptance-manifest.json),
  and [ROMFS manifest](evidence/STAGE0_3/rootfs/system-rootfs-manifest.json).
- Full evidence: [primary-root guest](evidence/STAGE0_3/rootfs/emulator-primary-root-guest.json),
  [rootfs acceptance](evidence/STAGE0_3/rootfs/emulator-rootfs-apps-acceptance.json),
  [fault matrix](evidence/STAGE0_3/rootfs/emulator-root-recovery-matrix.json),
  [native RAM fixture manifest](evidence/STAGE0_3/rootfs/native-acceptance-manifest.json),
  [ROMFS manifest](evidence/STAGE0_3/rootfs/system-rootfs-manifest.json), and
  [fault fixture manifest](evidence/STAGE0_3/rootfs/recovery-fault-fixtures.json).
- Physical read-only filesystem acceptance remains pending because no
  compatible existing SD fixture has been established. No physical storage was
  modified.

## Gate C: Final Partition Layout & Writable `ext2` Virtual Acceptance

### Partition Roles, Mount Paths, Limits and Recovery

| Partition / Volume | Filesystem | Access | Mount Path | Size / Limit | Role & Recovery |
|---|---|---|---|---|---|
| Recovery initramfs | Linux initramfs | Read-only (RAM) | `/` (fallback) | Minimal (`lavinit`, `lavsh`, `lavxfer_tty`) | Recovery root retained if SD is absent, unpartitioned, invalid ROMFS, or fails init/shell preflight. |
| System partition (`/dev/mmcblk0p1`) | **ROMFS** | Read-only | `/` (via `MS_MOVE`) | Fixed image (no runtime write) | Immutable OS binaries (`/bin/busybox`, applets, `/bin/lavinit`, `/bin/lavsh`, `/bin/lavxfer_tty`). Zero decompression buffers. |
| Runtime scratch | `tmpfs` | Read-write (RAM) | `/tmp` | Bounded `262,144` B (`mode=1777`) | Ephemeral scratch space and LXF1 RAM-backed transfer target (`0 KiB` used when empty). |
| Writable user data (virtual-only `ext2`) | **ext2** | Read-write (virtual-only) | `/mnt` (probe) | Disposable image (`2–10 MiB` tested) | Mutable user data and large `LavVM` backing files. **Physical SD writes remain `DEFERRED` / disabled.** |

### Virtual-Only Guest `ext2` Read-Write Evidence (`EXT2-RW-3D: PASS`)

- Driver patch: `patches/0040-mmc-mt6261-virtual-only-cmd24.patch` (strictly `default n`, `#ifdef CONFIG_MMC_MT6261_VIRT_RW`). Canonical physical kernel builds remain strictly read-only.
- Emulator guard: `MsdcController(allow_cmd24_write=False)` by default; `CMD24` word `0x2898` verified against pinned `references/re-mt6261/firmware/hal/sd.c`.
- Isolated virtual-only kernel: `build/out/virt-only/mt6261-virt-sd-rw/arch/arm/boot/Image` (`14ad3f8151545518ff53b6c70a96c54a22e8b806632a0ef6570d1cbf70f68724`, excluded from LavFlash depth-1 discovery).
- Result ([emulator-gatec-ext2-rw.json](evidence/STAGE0_3/emulator-gatec-ext2-rw.json)): **`EXT2-RW-3D: PASS`**, `65,008,887` instructions, `err=None`, `cmd17=46`, **`cmd24=38`**.
- Verified operations: seed read, create, modify, rename, `mkdir` + nested write, unlink, `sync()`, `umount` RW, remount RO, persisted readback, and final `umount`.
- Independent host verification: `e2fsck -fn` reported **0 errors** (`15/248` files, `92/2016` blocks); `debugfs` verified `/hello.txt`, `/renamed.txt`, `/sub/nested.txt`, and absence of deleted `/keep.bin` and `/created.txt`.
- Physical status: **`DEFERRED`** (no physical SD write or format authorized).
