# OPT-07 — LCD DMA Feasibility Research

Date: 2026-12-27  
Provenance: `references/re-mt6261/firmware/hal/lcd.c:264–267`.

- BareOS explicitly defaults to **`dma_dead = 1u`** (`/* Keep PIO active: ui_fb is pre-swapped for PIO */`) even with `LCD_DMA_DIAG` available.
- With optimized burst PIO (`patches/0044`), the theoretical full-frame bus transfer time at `26 MHz` XTAL (`sif_ticks = 22`) is **`~31.5 ms`** (`~31 FPS` ceiling), and at `132 MHz` MPLL (`sif_ticks = 15`/`8`) is **`~22 ms`**.
- Therefore, **DMA is NOT required** to reach the preferred 20–30 FPS target, and keeping PIO eliminates DMA cache-coherency hazards and historical stall risks.
