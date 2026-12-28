# LavOS Performance Budgets

Updated: 2026-12-29

These values are engineering targets, not achieved results. Each measurement
must identify its artifact, configuration, workload, and validation level.
Emulator timing is not a physical throughput measurement.

## Initial targets

| Metric | Initial target | Evidence state |
|---|---:|---|
| Persistent cold boot | Under 5 s where achievable | `TODO`; measure from a defined power-on boundary. |
| Keypad to visible response | Under 100 ms where achievable | `HARDWARE_PENDING`; GUI v5 input was slow and v6 is not physically validated. |
| Built-in app launch | Under 1 s | `TODO`; measure representative light and heavy apps. |
| Home-screen available RAM | Above 2 MiB if optimization permits | `TODO`; existing GUI v5 observation reported 1,136 KiB `MemAvailable`, so the target is not currently met. |
| Idle redraw | Near zero unnecessary full-screen updates | `HARDWARE_PENDING`; v6 throttles updates, physical effect is unverified. |
| Memory stability | No sustained leak or fragmentation growth | `TODO`; require repeated lifecycle and storage runs. |
| System timing | Monotonic and elapsed time agree within an established tolerance | `HARDWARE_PENDING`; fast calendar progression is physically observed. |
| LCD updates | Partial updates avoid unrelated pixel writes | `EMULATOR_VALIDATED`; physical latency comparison remains open. |
| USB and storage | Reliable bounded operations with clear recovery | Existing USB serial/LXF1 and read-only SD have physical evidence; broader cases remain open. |

## Current evidence anchors

| Baseline | Known result | Limit |
|---|---|---|
| Persistent GUI v5 | 1,186,080-byte bundle; SHA-256 `edfb28471f7a6ce06b01da9f8283f37a907b46e43440c2f109e5e78bb942dea9`; physical GUI started. | Current flashed version is unknown; timing and input issues remain. |
| GUI v6 candidate | 1,186,080-byte bundle; SHA-256 `d706022bd094cd1ebd2360ddce939a946e2ea6cf5fbb802e680060ca2b6c1613`; redraw throttle included. | Physical responsiveness is pending. Kernel came from the earlier prepared tree. |
| GUI v5 runtime memory | `MemTotal=2912 kB`, `MemFree=1268 kB` before GUI and `1220 kB` after, `MemAvailable=1136 kB`, `Slab=1080 kB`, `KernelStack=112 kB`. | Single physical checkpoint; not a general profile or post-transition campaign. |
| Kernel XIP guest | 171,128-byte kernel RAM span and 1,408 KiB virtual `MemTotal` gain versus one RAM-copy guest profile. | LavEmu only; no physical XIP claim. |
| Dirty-region guest | Focus move emitted 11,592 bytes compared with a 40,960-byte home initialization. | Guest output evidence; physical transfer timing is not measured. |
| Native memory diagnostic guest | Three meminfo and buddy snapshots passed around a 16 KiB probe; highest observed free buddy order was 6 (256 KiB). | One virtual HWA profile only; not physical allocator evidence or proof of the v1-v4 GUI failure mechanism. |

## Comparison matrix

| Comparison | Baseline | Candidate | Required report |
|---|---|---|---|
| Kernel placement | RAM copy | Kernel XIP | Image size, resident RAM, boot time, device/recovery behavior. |
| Application placement | RAM-loaded bFLT | PIC/GOTPIC XIP | Text placement, writable memory, app launch time, repeated use. |
| Allocator | SLAB | SLOB | PTY and no-PTY memory, fragmentation, allocation failures, latency, stability. |
| Cache/MPU | Disabled | Evidence-backed enabled profile | MMIO correctness, DMA coherency, NOR speed, RAM, regressions. |
| LCD path | Original PIO | Burst PIO/dirty rectangles | Pixel equality, full/partial latency, bytes, CPU stalls. |
| Draw buffers | 8/10/16/20 rows | Each alternate profile | RAM, transfer count, visible response, correctness. |
| Fonts | Current compact set | Subset profiles | Binary/RAM savings, glyph coverage, native-size readability, theme parity. |
| App initialization | Eager | Lazy | Launch delay, resident RAM, transition latency, crash recovery. |
| Storage cache | Minimal/no cache | Bounded cache/read-ahead | Throughput, memory, cancellation, consistency. |

## Measurement rules

- Change one independent variable where practical and keep workload and
  artifact identity fixed.
- Record boot, home, app, transition, storage, and USB memory snapshots with
  `MemTotal`, `MemFree`, `MemAvailable`, slab fields, stack, cached pages, and
  available allocator/heap details.
- Do not infer a contiguous allocation from total free memory. Record the
  allocation size/order and buddy state when available.
- Treat every target as provisional until enough physical measurements exist.
  Document any target change with the evidence and hardware limitation.
