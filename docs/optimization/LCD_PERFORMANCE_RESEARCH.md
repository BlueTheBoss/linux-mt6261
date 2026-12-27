# OPT-07 — LCD Rendering & Display Performance Research

Date: 2026-12-27  
Status: **`IMPLEMENTED`** (`patches/0044-lcd-optimize-pio-burst-and-dirty-region-fb.patch`).

## Root Cause of Slow Line-by-Line LavOS Rendering
Comparing `arch/arm/mach-mt6261/lcd_console.c` against `references/re-mt6261/firmware/hal/lcd.c:26–75,246–255`:

1. **4 extra uncached `LCD_SIF_CS` MMIO accesses per byte:** `sif_wait()` executed `R32(LCD+0x28) &= ~7; R32(LCD+0x28) = R32(LCD+0x28);` on **every byte** (`40,960 × 4 = 163,840` extra MMIO ops per full frame!). BareOS calls `lcd_sif_wait()` **once per pixel burst** (`lcd.c:54`).
2. **160 redundant `pixel_window()` setups per full `/dev/fb0` write:** `lcd_fb_write()` opened a new `128 × 1` window (`10+` command/data bytes) on every row instead of flushing one contiguous dirty-row window `pixel_window(0, y_first, 128, h)`.
3. **Per-write `kmalloc(256)`/`kfree()`:** replaced with a stack-local `staging[256]` buffer.
4. **Console glyph & row-clear overhead:** `draw_char()` and `fill()` now use `sif_wait()` once per burst + `sif_data_burst()`.

## Theoretical Bus Ceiling (Source-Backed)
- `26 MHz` XTAL (`sif_ticks = 22`): `~770 ns/byte` → `40,960 × 770 ns ≈ 31.5 ms/frame` (**~31 FPS theoretical ceiling**).
- `132 MHz` MPLL (`ST7735S`, `sif_ticks = 15`): `~545 ns/byte` → `~22.3 ms/frame` (**~45 FPS ceiling**); `GC9106` (`sif_ticks = 8`).
- **DMA note (`lcd.c:264–267`):** Even BareOS keeps `dma_dead = 1u` (`/* Keep PIO active */`). Optimized PIO burst transfers avoid DMA complexity and cache hazards.
