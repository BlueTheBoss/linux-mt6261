# Application backend research

Updated: 2026-12-26

This is a candidate inventory for LavOS Phase 11. It records upstream facts
and integration questions; it is not a selection or a claim of target
compatibility. No third-party source is vendored by this document.

## Candidate shortlist

| Feature | Candidate | Upstream facts | LavOS assessment and open checks |
|---|---|---|---|
| Calculator expression evaluation | [TinyExpr](https://github.com/codeplea/tinyexpr) | Small C99 parser/evaluator, two source files, no external dependencies, zlib license. Public API evaluates `double` values and can expose standard math functions. | Strong size/portability candidate, but floating-point software cost on ARM7 must be measured. Review parser allocation and bound expression length/depth before adoption. Calculator UI and keypad input remain unimplemented. |
| MP3 decoding | [minimp3](https://github.com/lieff/minimp3) | Single-header decoder, CC0-1.0. Upstream documents SSE/NEON optimization and a scalar path. Its published benchmarks are from a desktop i7 and are not relevant to MT6261 performance. | Candidate for an optional codec only. Build and disassemble with ARMv5TE flags, ensure SIMD paths are excluded, measure static and scratch memory, and benchmark actual guest execution. The upstream project also points to a distinct older fixed-point implementation; compare it before selecting. Audio hardware/output is a separate unresolved driver dependency. |
| JPEG decoding | [ChaN TJpgDec](https://elm-chan.org/fsw/tjpgd/) | Plain C99, small-system focus, reentrant API, callback-based input/output, configurable RGB565 output and downscaling. Upstream states a 3.5 KiB work area and 3.5–8.5 KiB code/rodata range. The upstream page grants broad use/modification/redistribution permission under the author's stated terms. | Promising for streaming on the 128×160 display. Verify the exact downloaded release and preserve its license notice. Measure ARMv5 code size, work area and worst-case input/output callback buffering. The published size is upstream guidance, not a LavOS measurement. |
| Minimal shell and utilities | [BusyBox](https://busybox.net/) | Project is GPL-2.0; source and build configuration obligations apply when distributing a binary. Upstream documents shell no-fork/standalone options. | BusyBox 1.36.1 is already integrated as a Stage 3 bFLT system utility. Selected applets and `hush -c` passed actual LavEmu guest checks. Interactive hush, physical execution and the complete command matrix remain open; see `docs/userspace/NOMMU_TOOLCHAIN_READINESS.md`. |

## Selection gates

Before adding any backend source to the repository:

1. Record an immutable upstream tag or commit, source URL, license text and
   required notices in `THIRD_PARTY_NOTICES.md`.
2. Build a small isolated probe with the actual ARMv5TEJ/NOMMU toolchain.
3. Inspect the produced ARM instructions and executable format.
4. Measure text, static data, stack and peak working memory separately.
5. Run functional and malformed-input tests on the host, then execute the
   actual target binary in LavEmu once that binary-loading path is available.
6. Keep physical hardware claims separate from emulator results.

## Current decision

TinyExpr, TJpgDec and minimp3 remain unselected Stage 4+ research. BusyBox is
not merely a candidate: its Stage 3 binary and selected guest execution are
documented separately. This file does not authorize or begin application
implementation; any future backend still needs a pinned source, license
review, target probe and measured memory/performance evidence.

## Sources consulted

- TinyExpr README and license metadata: <https://github.com/codeplea/tinyexpr>
- minimp3 README and license metadata: <https://github.com/lieff/minimp3>
- TJpgDec upstream feature and license page: <https://elm-chan.org/fsw/tjpgd/>
- BusyBox license and distribution guidance: <https://busybox.net/license.html>
- BusyBox FAQ, including shell no-fork/standalone configuration: <https://busybox.net/FAQ.html>

Sources were reviewed on 2026-12-26. Default-branch source references are
not immutable dependency pins; pin exact revisions only when a candidate is
selected for a reproducible build.
