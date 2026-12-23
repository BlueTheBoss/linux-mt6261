# Hardware considerations

| Design input | Evidence and status |
|---|---|
| 128 × 160 portrait, RGB565 | Firmware-reported specification and canonical reference canvas. The earlier 240 × 320 assumption is superseded. The pinned legacy firmware README lists ST7735S and GC9106 variants at 128 × 160 RGB565. See [handoff](../HANDOFF.md) and legacy `references/re-mt6261/README.md:17` at commit `630d5e3652751ba615e855f7d25c2177e86890c7`. Independently verify the physical panel, active area, orientation, pixel order and transfer format. |
| Physical keys | Basic keypad behavior is reported by legacy firmware. Verify directional, OK, numeric, soft-key, power, repeat and long-press event mappings on the target. |
| MT6261, NOMMU, roughly 4 MiB RAM | Linux 3.18.140 is the port baseline. The 4 MiB figure is reported physical PSRAM capacity. Application headroom remains unmeasured. See [hardware evidence](../HARDWARE_EVIDENCE.md) and [memory feasibility](../MEMORY_FEASIBILITY.md). |
| SD storage | Planned application and asset storage. See [storage architecture](../STORAGE_AND_MEMORY.md). |
| Graphics | Renderer independent. LVGL is a future candidate. Native 1:1 reference review covers layout. Font rasterization, contrast after RGB565 conversion and display behavior still need device validation. |

## Graphics memory estimates

RGB565 uses 2 bytes per pixel. These figures assume tightly packed rows of
128 pixels, with 256 bytes per row.

| Buffer choice | Calculation | Payload |
|---|---|---:|
| One full framebuffer | 128 × 160 × 2 | 40,960 bytes (40 KiB) |
| Two full framebuffers | 2 × 40,960 | 81,920 bytes (80 KiB) |
| One 20-row partial draw buffer | 128 × 20 × 2 | 5,120 bytes (5 KiB) |

Treat each row as a candidate, without assuming full or double buffering.
Stride padding, alignment, transport staging, fonts, decoded assets and
other working buffers add costs. Evaluate partial redraws, dirty regions,
opaque shapes, small icons and event-driven updates against the panel's
actual transfer behavior. Measure render latency, refresh behavior, font
storage and peak RAM on hardware before selecting a strategy.
