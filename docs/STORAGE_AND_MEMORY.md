# LavOS storage and memory architecture

The Lava A3 has a user-reported 32 GB SD card. LavOS will use SD for its Linux
root filesystem, applications, libraries, resources and persistent state. The
reported 4 MiB PSRAM is a physical capacity estimate. The usable RAM, SD
capacity and performance of the Linux port still need to be measured.

## Boot and SD root

| Location | Planned role |
|---|---|
| Internal NOR | Minimal boot and recovery infrastructure. A later boot stage may load the kernel from SD, or carry a small kernel in NOR if direct SD boot proves impractical. Verify recovery with a missing or unreadable card before relying on SD for normal boot. |
| SD system volume | Mount Linux root read-only initially. Place executables, runtime libraries and shared read-only resources here. Build the MMC host driver, block support, partition format and root filesystem into the kernel when mounting root directly. Use a small initramfs only if boot selection or diagnosis requires it. |
| SD writable volume or subtree | Store settings, per-app state, datasets and optional logs with quotas and explicit sync points. Keep transient caches disposable. A separate data volume is a candidate if it simplifies recovery or updates. |
| SYSRAM and PSRAM | Hold the bootstrap and the measured runtime working set. Budget kernel, DMA and all userspace allocations against verified usable memory. |

Evaluate a simple ext2 root for read-only bring-up and ext4 for writable
state where journaling helps recovery. Measure mount overhead, memory,
write amplification and power loss behavior before choosing. Use only
filesystem features understood by Linux 3.18.140 when preparing images.
An optional FAT exchange volume can serve host interoperability. Retain
Linux permissions and symlink semantics on the system filesystem.
The source-based controller findings and unresolved Linux requirements are
recorded in [the MSDC0 audit](MSDC_AUDIT.md).

Once basic kernel bring-up works, prioritize a Linux MSDC0 driver. Begin
with bounded PIO reads and compare sectors against a known image. Then
validate partition discovery and boot to a read-only SD root. Test writes
and recovery on a spare card before mounting user data read-write. Add DMA
after verifying alignment constraints, cache coherency and PIO fallback.
Legacy BareOS reports PIO reads and aligned DMA reads. They are board
evidence, with Linux driver behavior still open. See the legacy submodule
at `630d5e3652751ba615e855f7d25c2177e86890c7`, `README.md:93,115`,
and [hardware evidence](HARDWARE_EVIDENCE.md).

## NOMMU working set

Linux 3.18.140's `CONFIG_SWAP` depends on MMU and block support. Plan without
conventional swap, demand paging, ZRAM swap or transparent memory expansion.
A file mapping on NOMMU can require a contiguous RAM copy. Starting an
application or loading a library from SD still costs RAM for its resident
code and data unless an independently verified direct mapping is available.
Check the chosen executable format, relocation model and loader against
the [CPU compatibility assessment](CPU_COMPATIBILITY.md). See Linux
`init/Kconfig:211–219` and
[Linux NOMMU mapping documentation](https://www.kernel.org/doc/html/latest/admin-guide/mm/nommu-mmap.html).

- Stream assets using fixed-size buffers and incremental decoders. Use
  seekable indexes or tiled formats for random access and cap queued reads.
  Account for decoder workspace, error paths and rendering buffers alongside
  the input buffer.
- Expose profiles for SD read-ahead, dirty writeback thresholds and app cache
  quotas. Verify which tunables exist in the target build. Kernel writeback
  thresholds control dirty data, with clean page cache, metadata and
  driver buffers accounted separately. See baseline
  `Documentation/sysctl/vm.txt:109–156`.
- Experiment with NOR execute-in-place (XIP) for immutable code or recovery
  only after boot is stable. The ARM baseline exposes `XIP_KERNEL` and
  `XIP_PHYS_ADDR` in `arch/arm/Kconfig:1973–2005`. Validate fixed link
  addresses, NOR capacity, writable sections and relocation requirements,
  cache and instruction visibility, and behavior while NOR is busy.
  Kernel XIP and userspace XIP are separate experiments. SD is a block
  device and is outside the direct XIP path.

### Budget policy

Set budgets after hardware measurements. Each app and service should declare
limits for resident code and static data, stack, heap, buffers, caches and
temporary startup or restore allocations. The system budget also includes
reserved ranges, the kernel, allocator metadata, DMA, filesystem and block
caches, and room for diagnostics and recovery. Record steady state, peak
memory and the largest available contiguous allocation. Use quotas and an
admission check before launching work, with failure paths for pressure
that exceeds the planned reserve. Disk capacity and app quotas do not
provide memory isolation. Use the [reference memory report](MEMORY_FEASIBILITY.md)
as a measurement method, with MT6261 values filled in after bring-up.

## LavVM prototype

`userspace/lavvm/` now contains a host-buildable reference implementation.
Its API uses explicit offsets, a fixed block cache, clean-first LRU eviction,
dirty-block writeback and explicit `lavvm_sync()`. The caller owns and sizes a regular
backing file. The prototype is single-threaded, has no crash transaction or
checksum format, and is not integrated into device init or the SD filesystem.
Host tests cover bounds, partial blocks, eviction and sync, including an
injected short backing-file read that previously left a partially overwritten
evicted slot marked valid. Slot invalidation now prevents stale reads after
that failed fill. This is a host implementation milestone, not hardware or
NOMMU validation. Future work must
measure workload latency and account for duplicate filesystem caching and
temporary buffers before device integration.

## Application hibernation

Propose cooperative checkpoints. An app quiesces its work and serializes
bounded, versioned state to SD, using stable IDs, offsets and resource
names. Keep the previous valid checkpoint until the replacement is
committed. Evaluate writing a temporary file, syncing it, renaming it
within the same filesystem and syncing the parent directory where
supported. Verify those durability guarantees on the chosen filesystem
and card.

After a successful checkpoint, the supervisor can terminate the
process to reclaim its live RAM. On restart the app validates the saved
schema and loads state incrementally, then reopens files and recreates
resources. Save document edits separately from optional session state.
Define behavior for incompatible or corrupt checkpoints, full storage,
card removal and timeouts. Measure memory during save and restore,
including any overlap between the exiting and starting processes.

## Bring-up order and hardware acceptance

1. Boot the kernel with verified physical memory, exceptions, IRQs,
   timers and diagnostic output. Run a minimal userspace from RAM.
2. Bring up SD via PIO and prove read-only SD root. Validate write
   durability and recovery separately before enabling writable app state.
3. Measure launch peaks, cache behavior and storage latency before
   selecting default quotas and filesystem profiles. Evaluate NOR XIP,
   LavVM and app checkpoints as independent experiments after SD is stable.

Record the board, card, kernel configuration, filesystem, mount options
and workload. On hardware, measure sequential and random I/O, sync
latency including the tail, repeated boot and mount reliability, peak RAM
and contiguous allocation headroom. Exercise failure cases on a spare card,
including low space, removal, interrupted writes and checkpoint recovery.
Use the measurements to compare buffered and streamed workloads, PIO and
DMA, and RAM-resident and XIP builds. Phase 1 scope is documentation only.
