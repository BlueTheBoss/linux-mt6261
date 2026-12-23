# LavOS design

[Design Language](DESIGN_LANGUAGE.md) is the canonical specification for
LavOS Modern Monochrome Brutalism. Start with the [Obsidian home](references/home.svg)
and [Paper home](references/home-light.svg), then consult the relevant
guidelines before making UI decisions.

- [Design tokens](DESIGN_TOKENS.md) and [JSON token data](tokens.json)
- [Interaction and accessibility](INTERACTION_GUIDELINES.md)
- [Components](COMPONENTS.md) and [component reference](references/components.svg)
- [Application guidelines and all screen references](APPLICATION_GUIDELINES.md)
- [Typography](references/typography.svg) and [icons](references/icons.svg)
- [Hardware considerations](HARDWARE_CONSIDERATIONS.md)

The SVGs are standalone design references with a native 128 × 160 viewBox and explicit
positions. Their fonts resolve locally and rasterization can differ across
SVG renderers, simulators and the physical panel. Review at 1:1 and compare
future device captures at native resolution. The canvas follows the legacy
firmware report pending independent hardware verification.

All screen content, including times, dates, battery levels, connectivity,
file names, paths, artists, tracks, package data, notes, notifications,
process names, PIDs, settings values and system metrics, is illustrative.
A dash represents an unavailable value. These references make no claim
about operational graphics, shell, packages, playback, storage or other
device capabilities.
