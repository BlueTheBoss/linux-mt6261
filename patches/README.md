# Kernel patch series

Every project-owned Linux source change belongs in a numbered patch listed in
[`series`](series). The pinned upstream checkout under `build/` is kept clean;
`make prepare-kernel` exports the pinned source and applies this ordered series
to an ignored generated tree.

The current patch updates three ARM assembly section declarations to modern
GNU assembler syntax. Linux 3.18.140's ARM7TDMI source otherwise fails with the
pinned Binutils 2.47 assembler before it can build the reference image. This is
a build compatibility patch, not MT6261 hardware support.

Patch 0002 fixes the decompressor's BSS size lookup in a fresh output
directory. The lookup now uses the top-level output path directly.

Patch 0003 makes Kbuild honor an explicitly pinned timestamp when reusing an
output directory previously built with different metadata.
