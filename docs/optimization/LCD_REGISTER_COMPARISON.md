# OPT-07 — LCD Register & Driver Comparison

| Item | LavOS Baseline (`LCD-A`) | BareOS (`re-mt6261/hal/lcd.c`) | LavOS Optimized (`LCD-B/C`, `patches/0044`) |
|---|---|---|---|
| `LCD_SIF_CS` (`0xA0450028`) wait | **Per byte** (`163,840` ops/frame) | **Once per burst** | **Once per burst** |
| `sif_ticks` pacing | `22` (XTAL) / `8` (GC9106 MPLL) | `22` (XTAL) / `15` (ST7735S) / `8` (GC9106) | Same verified pacing (no unsafe under-pacing) |
| `/dev/fb0` window setup | **160 windows/frame** (`128×1`) | Dirty-region burst | **1 contiguous dirty-row window** (`128×h`) |
| `/dev/fb0` staging buffer | `kmalloc`/`kfree` per write | Static `.psram_bss` | Stack-local `256` B (zero heap churn) |
| DMA (`dma_dead`) | Not used (PIO) | `dma_dead = 1u` (PIO) | PIO (safe, no DMA stall risk) |
