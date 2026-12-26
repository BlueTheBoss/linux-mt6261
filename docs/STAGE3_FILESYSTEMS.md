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
