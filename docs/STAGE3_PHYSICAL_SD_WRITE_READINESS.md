# LavOS — Stage 3D: Physical SD Write Readiness Assessment

Date: 2026-12-26
Status: **`HARDWARE_PENDING` / NOT AUTHORIZED** (canonical physical driver remains **read-only**, `CONFIG_MMC_MT6261_RO=y`).

## Verified Read-Only Foundation

- Physical `SD-001` / `SD-002` verified `CLK_CONDD=0`, `GPIO32–36` dedicated `PUPD`/`R0`/`R1`, unique 1-of-48 R2 order `(3, 2, 1, 0)` MSB-first, card `SD32G` (`62,333,952` × `512 B`), `/dev/mmcblk0`, `/dev/mmcblk0p1`, and 11 repeated `CMD17` single-block reads.
- `Stage 3A` verified actual Linux guest read-only `ROMFS` mounting, `getdents64`, `lseek`, exact byte matching (`9,000 B`), `ENOENT`, and `umount2` over `/dev/mmcblk0p1`.

## Unresolved Requirements Before Physical Write Authorization

1. **Write command path (`CMD24` single-block write)**: Not implemented in physical `msdc_host.c`; requires FIFO TX fill timing, `SDC_DATSTA` busy/CRC/timeout semantics, and `CMD13` post-write card-state polling verified against pinned legacy `references/re-mt6261/firmware/hal/sd.c`.
2. **Write-protect & bounds enforcement**: Must enforce partition/image boundary checks and never touch MBR/reserved partitions during initial tests.
3. **Spare card requirement**: Physical write tests must run exclusively on a disposable spare SD card (never the user's primary card).
4. **Power-loss / crash consistency**: `ext2` without journaling requires `fsck` after unexpected power loss; verify clean `umount` / `sync` latency before enabling writable user data.
5. **Explicit authorization**: Separate owner authorization is required before adding or flashing any write-capable MSDC driver.

## Virtual Storage Policy

LavEmu virtual SD storage (`emulator/lavemu/storage.py`) supports read-only images and disposable copy-on-write overlays for host/emulator testing without touching physical media.
