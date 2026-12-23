# Design tokens

[tokens.json](tokens.json) is the machine-readable reference for documentation.
Values are in reference pixels and RGB hex. Resolve semantic colors per theme.
Paper has no dedicated inactive swatch. Use its secondary foreground for
legible inactive labels and its secondary border for nonessential outlines.
Keep the same silhouettes and alignment in both themes.

| Color | Obsidian | Paper |
|---|---|---|
| Background | #090909 | #F5F5F5 |
| Surface | #181818 | #E5E5E5 |
| Primary foreground | #FFFFFF | #090909 |
| Secondary foreground | #AAAAAA | #555555 |
| Primary border | #FFFFFF | #090909 |
| Secondary border | #444444 | #BBBBBB |
| Inactive indicator | #555555 | Secondary foreground or secondary border by role |
| Selected background | #FFFFFF | #090909 |
| Selected foreground | #090909 | #FFFFFF |

| Type role | Size | Weight |
|---|---:|---|
| Home clock | ~31 px | Bold |
| Lock clock | 37 px | Bold |
| Primary heading | ~19 px | Bold |
| Large metric | 22 px | Bold |
| Secondary heading | 13 px | Bold |
| Application label | 8–10 px | Bold |
| Body | 9–10 px | Regular |
| Secondary information | 8 px | Regular |
| Soft-key label | 8 px | Medium |
| Terminal | ~8 px | Regular |

The references use approximately −1 px tracking on clocks and −0.35 px on
large headings. Type sizes and tracking are starting points. Give long labels
more room or simplify the view before reducing type. Review at native size,
then validate rasterization and glyph coverage on the actual panel. SVGs
use local font fallbacks where needed.

| Geometry | Value |
|---|---:|
| Reference canvas / color format | 128 × 160 px / RGB565 |
| Horizontal margin / content width | 6 / 116 px |
| Spacing unit | 2 px |
| Horizontal / home vertical grid gap | 2 / 3 px |
| Tile width / home tile height | 57 / 36 px |
| Standard row height | 18 px |
| Status / soft-key area height | 17 / 14 px |
| Border / major divider | 1 / 2 px |
| Corner radius | 0 px |
| Primary icon / reference stroke | 13–14 / approximately 1 px |

Design positions are in native reference pixels. Optical adjustments may
improve legibility while preserving the canonical home coordinates.
