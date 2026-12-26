# LavOS — Stage 3F: Persistent Boot & Recovery Infrastructure Readiness

Date: 2026-12-26
Status: **Virtual infrastructure `HOST_VALIDATED`; Physical NOR installation `NOT AUTHORIZED` (`HARDWARE_PENDING`).**

## Target Standalone Boot Architecture

```text
MediaTek BootROM (0x00000000 / USB 0E8D:0003 fallback)
  -> GFH-wrapped LavOS bootloader (NOR)
  -> PSRAM / EMI remap & clock initialization
  -> Load audited Linux Image (from NOR recovery slot or SD system volume)
  -> Linux 3.18.140 NOMMU start_kernel()
  -> lavinit (PID 1) mounts devtmpfs/proc/sysfs + SD ROMFS (/dev/mmcblk0p1 -> /mnt), validates & MS_MOVEs to /
  -> execve("/bin/lavinit", "--sd-root") -> /bin/lavsh  [fallback: RAM recovery /bin/lavsh shell]
```

## Existing Reused Infrastructure (`HOST_VALIDATED`)

- **GFH metadata & layout auditors**: `tools/mt6261/gfh_scan.py`, `tools/mt6261/gfh_audit.py`, `tools/mt6261/flash_layout_audit.py` (all unit tests passing in `lavos_acceptance.py --mode quick`).
- **Virtual NOR & SFI models**: `emulator/lavemu/nor.py` with read-only base mapping, disposable copy-on-write overlays, erased-only placement, and fault/append/rollback tests.
- **Virtual installer**: `tools/mt6261/test_virtual_nor_install.py` validates manifest digests, explicit geometry, overlap rejection, mid-install failure cleanup, and preservation of valid pre-existing overlays.
- **SYSRAM stage selftests**: `6/6` artifact-dependent handoff & corruption-rejection profiles passing via `lavemu stage-boot --selftest`.

## Flash Layout Boundaries (Unverified Physical Regions Stay Unknown)

- **NOR total capacity**: `4 MiB` (`JEDEC EF7016`, XIP base `0x10000000`, reported).
- **Preserve untouched**: Stock boot area `< 0x00A000`, upper locked flash, and calibration/FTL/NVRAM (`0x2B5000–0x300000` reported).
- **Historical candidate slot**: `0x00A000–0x1FC000` (reported, `docs/HANDOFF.md`) — NOT certified for physical writes without fresh read-only dump verification.
- **No physical NOR write backend**: LavFlash and the virtual installer are restricted strictly to RAM boot and disposable virtual NOR files.

## Remaining Blockers Before Physical Persistent Installation

1. Verified complete cold-boot PSRAM/PLL/watchdog initialization equivalent to stock BootROM/bootloader handoff.
2. Complete read-only verification of actual device NOR region boundaries and GFH headers on the target unit.
3. Proven recovery path (confirmed BootROM USB `0E8D:0003` entry after failed NOR boot) and full verified off-device backup stored privately.
4. Explicit separate owner authorization prior to any physical NOR erase/program operation.
