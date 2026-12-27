# LavOS — Measured Memory Budget & Configuration Comparison (`OPT-04`, `OPT-02`, `OPT-03`)

Date: 2026-12-27

## Configuration Comparison Matrix

| Metric | Config A (RAM-copy, cache OFF) | Config B (**Persistent GFH XIP `0x1000A7B0`, cache OFF**) | Config B Gain |
|---|---:|---:|---:|
| Kernel artifact | `minimal-recovery` (`0c9059c3…`) | `lavos-xip-gfh-0x00a000.bin` (`53932523…`) | — |
| Boot stub instructions | `1,599,904` (copies Image) | **`59`** (direct jump) | **-99.996%** |
| Kernel RAM residency | `1,690,744` B (`1.61 MiB`) | **`171,128` B (`167.1 KiB`)** | **`-1,519,616` B (`-89.9%`)** |
| **`MemTotal`** | `2,400 KiB` | **`3,808 KiB`** (`952` pages) | **`+1,408 KiB` (`+58.7%`)** |
| **`MemFree`** | `1,660 KiB` | **`3,012 KiB`** (`753` pages) | **`+1,352 KiB` (`+81.4%`)** |
| `MemAvailable` (Config A physical) | `1,472 KiB` | *(not yet measured on physical XIP)* | — |
| Kernel execution | PSRAM (`0x00008xxx`) | **Mapped NOR (`0x1000A7B0..0x1016A798`)** | `nor_pc_confirmed: true` |
| NOR slot usage (`0x00A000..0x1FC000`) | `1,601,728` / `2,039,808` B | **`1,597,628` / `2,039,808` B** (`442,180` B headroom) | `-4,100` B |
| Evidence level | `HARDWARE_VERIFIED` (`206fadbc…`) | **`EMULATOR_VALIDATED`** (`53932523…`) | Pending physical test |

### Why `-1,519,616 B` Residency Equals `+1,408 KiB` (`+1,441,792 B`) `MemTotal`
- `1,519,616 - 1,441,792 = 77,824 B` (`76 KiB`), accounted for by:
  - Initramfs pages retained in page cache/rootfs and page-rounding of `PAGE_SIZE` (`4 KiB`) boundaries.
  - Slightly larger `.data` in `vmlinux` XIP (`80,224` B vs `67,936` B, `+12,288` B) because `.init.data` that cannot be discarded is grouped differently under `CONFIG_XIP_KERNEL`.
  - Freeing unused init memory drops from `68 KiB` (RAM) to `12 KiB` (XIP) because `.init.text` stays in NOR rather than PSRAM.

## Projected Stage 4 Graphical Budget (with Config B XIP)
- **Free PSRAM before UI:** `~3,012 KiB` (vs `~1,660 KiB` RAM-copy baseline)
- Already allocated in kernel: `/dev/fb0` shadow (`40 KiB`) — **do not double-count**
- Recommended LVGL partial draw buffer (`128 × 16 × 2 B` double-buffered): **`8 KiB`**
- Concurrent native UI binary + widgets + assets: comfortably **`512 KiB – 1 MiB`** (with large assets on **LavVM** `4 KiB` cache) while still retaining **`> 1.5 MiB` headroom** for BusyBox, USB, and MMC buffers!
