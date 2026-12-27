# LavOS — Performance & Memory Comparison

Date: 2026-12-27

| Metric | Baseline (`Config A`, RAM-copy) | Optimized (`Config B` / `OPT-07`) | Delta | Evidence Type |
|---|---:|---:|---:|---|
| Kernel RAM residency | `1,690,744 B` | `171,128 B` | **`-1,519,616 B` (-89.9%)** | Linker / LavEmu |
| `MemTotal` | `2,400 KiB` | `3,808 KiB` | **`+1,408 KiB`** | Physical (A) / LavEmu (B) |
| `MemFree` | `1,660 KiB` | `3,012 KiB` | **`+1,352 KiB`** | Physical (A) / LavEmu (B) |
| Boot stub instructions | `1,599,904` | `59` | **`-1,599,845`** | LavEmu |
| `LCD_SIF_CS` wait ops/frame | `163,840` extra | `1` per burst | **`-163,840` MMIO ops/frame** | Source / LavEmu (`14/14`) |
| `/dev/fb0` window setups (full frame) | `160` | `1` | **`-159` windows/frame** | Source / `patches/0044` |
| LCD bus ceiling (`26 MHz` XTAL) | — | `~31.5 ms/frame` (`~31 FPS`) | — | Source-backed calculation |
| LCD bus ceiling (`132 MHz` MPLL) | — | `~22.3 ms/frame` (`~45 FPS`) | — | Source-backed calculation |
| `LXF1` USB throughput | `2,953.6 B/s` | — | — | Physical (`CL-02`) |
| SLAB vs SLOB (no-PTY) | `2,340 KiB` avail | `2,360 KiB` avail | `+20 KiB` | Physical (SLAB retained) |

> Host wall-clock times and emulator instruction counts are never equated to silicon performance.
