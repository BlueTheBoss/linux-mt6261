# Phase 08 memory profile

## Scope

The measured physical PSRAM is approximately 4 MiB. The currently verified
USB serial kernel remains the release candidate for RAM development. This
document compares that configuration with a separate SLOB and smaller-log
candidate; it does not change the stable configuration or claim a runtime
memory improvement without a physical measurement.

## Hardware baseline

In the verified interactive serial session, Linux reported:

| `/proc/meminfo` field | Observed |
|---|---:|
| MemTotal | 3,016 KiB |
| MemFree | 1,876 KiB |
| MemAvailable | 1,724 KiB |
| Slab | 1,020 KiB |
| SReclaimable | 228 KiB |
| SUnreclaim | 792 KiB |
| KernelStack | 104 KiB |

These are a single hardware sample with USB gadget serial and the diagnostic
bFLT init running. They are not a settled benchmark and cannot be directly
compared with the SLOB candidate until that candidate is booted and the same
files are queried.

## Matched host build comparison

Both images were built from the current tracked source and include the same
2,512-byte bFLT `/init` (SHA-256
`ff134aa2337234c5a12cf1729410f98893e61bb9450fa766c7f392ee30c10f1f`). Both
passed the project ARM instruction/CP15 and image-layout audit. The
candidate differs by selecting `CONFIG_SLOB=y` instead of `CONFIG_SLAB=y`
and changing `CONFIG_LOG_BUF_SHIFT` from 14 to 13. No other resolved kernel
configuration difference was observed apart from allocator-dependent
symbols/config and the initramfs path.

| Metric | Serial control | SLOB candidate | Difference |
|---|---:|---:|---:|
| Raw Image | 977,504 B | 969,184 B | -8,320 B (-0.85%) |
| ELF text | 901,788 B | 890,184 B | -11,604 B |
| ELF data | 72,836 B | 72,556 B | -280 B |
| ELF BSS | 48,336 B | 40,048 B | -8,288 B (-17.1% of control BSS) |
| Linked RAM span | 1,025,840 B | 1,009,232 B | -16,608 B |

The allocator and log-buffer changes compile and pass static audits. Static
Image and BSS reductions do not predict the runtime `MemFree`, fragmentation,
allocation latency, or USB stability. SLOB must be measured on hardware
before adoption. The 8 KiB log-buffer reduction also reduces retained printk
history and should be evaluated against diagnostic usefulness.

## Build artifacts

- Control config: `configs/mt6261_usb_serial_defconfig`.
- Control output: `build/out/mt6261-usb-control/`.
- Control Image SHA-256:
  `1a09908418eebb70e5d0324edf1662a6a052d9b4a06633798c125543f6bb77af`.
- Candidate config: `configs/mt6261_usb_serial_small_defconfig`.
- Candidate output: `build/out/mt6261-usb-small/`.
- Candidate Image SHA-256:
  `498ff93ee294aeb181ff0be52cecddba8e9642e39e51b0eb3e60f91f19d13f64`.
- Both stage binaries are 556 bytes with SHA-256
  `2efb47bbc62f2abb96b8b22c9c7908c0f77d4d947cd2cfafd5911c1394abe9f3`.

Build inputs use Linux 3.18.140, `arm-none-eabi-gcc` 16.2.0, and the
repository's pinned patches. Build logs contain pre-existing old-kernel and
new-host-compiler warnings, including the RWX `vmlinux` segment warning.

## Next measurement

`MEM-002` in `docs/PENDING_HARDWARE_TESTS.md` boots the candidate by RAM and
queries `meminfo`, `interrupts`, `uptime`, and repeated USB serial commands.
Keep the control image available. If the candidate fails, return to the
control configuration; do not infer a hardware regression from host build
results alone.

## Open work

- Compare runtime free/available memory, Slab fields, KernelStack, boot time,
  USB reliability, and `/proc/slabinfo` where enabled.
- Profile USB request/TTY allocations under repeated and sustained traffic.
- Identify why the verified baseline's reported Slab is 1,020 KiB before
  making additional allocator or cache-sizing changes.
- Keep external AHB cache disabled; see `docs/CACHE_FEASIBILITY.md`.

## LavEmu matched guest measurement (2026-12-25)

The `memory` guest profile sends `help`, `uptime`, `meminfo`, and `uptime`
through the actual Linux gadget serial path. It parses procfs output from the
guest, enforces the 4 MiB guest-RAM bound, requires core allocator fields, and
checks that uptime does not regress. The virtual host and tick cadence are
synthetic; elapsed host seconds and allocator performance are not physical
measurements.

The matched SLAB image is the validated emulator RTC image
(`build/out/mt6261-emulator-rtc/arch/arm/boot/Image`, 1,011,328 bytes,
SHA-256 `2554dca7f612ba8bf0c2b24bc33a3f6daa73b435655f14e71e5db5166d95ce81`).
Its guest run passed after 18,310,353 instructions (201.28 host seconds):
`MemTotal=2,984 KiB`, `MemFree=1,800 KiB`, `MemAvailable=1,648 KiB`,
`Slab=1,060 KiB`, `SReclaimable=232 KiB`, `SUnreclaim=828 KiB`, and
`KernelStack=104 KiB`. Guest uptime increased from 17.68 to 17.91 seconds.
The JSON is retained in ignored build output at
`build/out/mt6261-emulator-rtc/memory-regression.json`.

A matched emulator SLOB/reduced-log config was added as
`configs/mt6261_emulator_rtc_small_defconfig`. Its image is 1,011,232 bytes
(SHA-256 `b7531d8189da91d7608072353512d827edee543173c43736d1438ffc79551312`)
and passed the static ARM/image audit. The guest did **not** reach USB
enumeration or `/init` within 24,000,000 instructions. A diagnostic trace
ended in repeated `slob_page_alloc`/`slob_next` execution around
`0x0004f9fc`–`0x0004fa54`, with 1,704 IRQ deliveries and 2,370 modeled GPT
ticks, no guest exception, and no serial response. This is an observed guest
stall in the current LavEmu run; it does not establish whether SLOB is
incompatible with this kernel configuration or the emulator's scheduler and
memory model exposes a defect. No candidate runtime memory values were
obtained. The SLOB candidate must not replace the known SLAB configuration.

To isolate the smaller log buffer, a second image selected SLOB while
retaining `CONFIG_LOG_BUF_SHIFT=14`
(`configs/mt6261_emulator_rtc_slob_defconfig`). Its 1,011,232-byte Image
(SHA-256 `609ab94fb9e86e44903cedf6f0ddc97ca784fe4a18afe33ad6d8984453d65b6d`)
also passed the static audit, then failed the same 24M-instruction guest gate:
no USB enumeration, no `/init`, and no exception. This makes the reduced
printk buffer an unlikely cause. The current evidence points to the SLOB path
or an emulator interaction with it, but does not yet distinguish those
explanations. A third, distinct trace extended the SLOB/original-log-buffer
guest run to 32,000,000 instructions. It still did not reach trace stage 12,
USB enumeration, or `/init`; it recorded 3,170 virtual GPT ticks, 2,144 IRQ
deliveries, and no guest exception. The 128 periodic PC samples included 32
in `slob_page_alloc`, 17 in `slob_next`, and 32 in scheduler load accounting;
these samples establish continued guest activity, not an allocator deadlock.
The capture is
`build/out/mt6261-emulator-rtc-slob/memory-32m-trace.json`, SHA-256
`10ddee8e09c72eb3271de6aecf1a58751185bc52a8adebc46f4c721a9f72e982`.
After the two 24M configuration variants and this higher-budget trace, stop
repeating the same SLOB boot. Further emulator work needs focused initcall or
allocator-progress instrumentation; the physical `MEM-002` comparison remains
independent. The original 24M result JSON is
`build/out/mt6261-emulator-rtc-slob/memory-regression.json` in ignored build
output (SHA-256
`a7f4d4981bc4c475fc6df202dc5221e3d51bd3004186e5376f650f3f544ce7f1`).

The physical `MEM-002` comparison remains `HARDWARE_PENDING`. Emulator results
do not replace that hardware test.

## PE-03 LavTest buddy-order profile (2026-12-29)

The hardware-acceptance `memory` test now captures `/proc/meminfo` and
`/proc/buddyinfo` before, during, and after its bounded 16 KiB allocation and
touch probe. Buddy block counts are summed by order across reported nodes and
zones, with the highest nonzero order recorded for each snapshot. The derived
block size is only the nominal size of an observed free buddy block; zone
constraints, reserved pages, fragmentation, and concurrent allocations mean
it does not guarantee a userspace allocation can obtain that block.

The separate candidate Image
`build/out/mt6261-pe03-memory-v2/arch/arm/boot/Image` (1,804,864 bytes,
SHA-256 `5bbb18eaf62be11d92051e2560846677b5f9a8f5438c91080cb25f538e49e409`)
booted as an actual Linux guest in LavEmu and completed native LavTest over
virtual USB serial. The guest reported `MemTotal=2,392 KiB`; before/active/after
`MemAvailable` was 1,100/1,080/1,100 KiB. Buddy order counts (ascending from
order 0) were `3,2,2,2,2,2,2,0,0,0,0` before, `4,3,2,1,2,2,2,0,0,0,0`
during, and the initial vector after freeing the probe. Thus the highest
observed free order was 6, a nominal 256 KiB block, in this virtual profile;
there were no order-7 blocks in these snapshots. This does not prove why GUI
v1-v4 faulted physically, and the probe was 16 KiB rather than a reproduction
of the suspected GUI allocation. The LavTest record also reports the nominal
largest buddy block directly as 262,144 bytes for all three snapshots. The
exact raw record and artifact
identity are retained in
`docs/evidence/product/pe03-memory-buddy-lavemu.json`.

The v2 diagnostic is one step toward PE03-01. A v4 candidate adds a bounded
anonymous mmap probe through order 7 and records memory while the successful
mapping is live. Boot/app transitions, storage and USB-load snapshots, and
heap/stack/LVGL high-water remain open. Physical acceptance remains pending.

## Retained LavShell bFLT mapping estimate

The host audit in `tools/mt6261/audit_bflt.py` now models the Linux 3.18.140
`binfmt_flat` private mapping and NOMMU `get_order()` request. For the retained
v6 `build/out/gui-retained/lavshell.bflt` (199,980 bytes,
SHA-256 `51dcab3f726dcc6563600d065d2423a469cba4558adb27cdf1c7476bb8670d92`),
the RAM-copy formula gives a 248,512-byte minimum request and a 249,856-byte
page-aligned mapping. With 4 KiB pages this is order 6, a 262,144-byte buddy
block. The request uses 195,312 bytes of text including the bFLT header, 216
data bytes, `max(36,596 BSS + 16,384 header stack, 4,452 relocation bytes)`,
and one 4-byte shared-library slot.

This is a lower bound because `load_flat_binary()` also adds exec argument and
environment strings, argv/envp pointers, and stack alignment reserve. For this
candidate, up to 13,632 bytes of that additional stack still leaves the request
at or below 262,144 bytes (order 6); 13,633 bytes raises it to order 7. The
actual runtime overhead must be read from the exec inputs or instrumented in
the kernel. The exact v1-v4 artifacts are not present in the current build
output, so this calculation cannot establish their mapping requests. Linux
source confirms that NOMMU private mappings request `alloc_pages()` at
`get_order(len)`, and that a later failure after `flush_old_exec()` can be
reported as SIGSEGV. These facts make contiguous allocation failure a
source-supported hypothesis, not proof of the historical physical cause.
Source hashes, profile identity, and the calculation are in
`docs/evidence/product/pe03-bflt-mapping-audit.json`.

The fresh HWA candidate `build/out/mt6261-pe03-memory-v4/arch/arm/boot/Image`
(1,804,864 bytes, SHA-256
`a00690b10bcbbf49191ec31b35244a4854f926ad720f895a15ee36cd32006056`) ran the
native `memory` test through virtual USB in LavEmu. In two runs, anonymous
private mmap failed at order 7 with `ENOMEM`, then succeeded at order 6
(262,144 bytes), was touched, snapshotted while live, and unmapped. During the
mapping, `MmapCopy` rose from 148 to 404 KiB and the order-6 buddy count fell
from 2 to 1; after unmap both returned to their pre-probe values. `MemFree`
also returned to 1,020 KiB. The report initially flagged the subsequent
`MemAvailable` decrease and `Unevictable` increase for investigation; it did
not prove a clean reclamation result. The probe caps temporary requests at
512 KiB and an order-7 success would only prove availability up to that cap.
The raw v4 records are in
`docs/evidence/product/pe03-memory-mmap-lavemu.json`.

## PE-03 ramfs accounting follow-up (2026-12-29)

The v4 `MemAvailable`/`Unevictable` change is explained by the HWA guest's
ramfs-backed initramfs root. Linux 3.18 `ramfs_get_inode()` marks each inode
mapping unevictable. The unevictable-LRU documentation describes reclaim moving
ramfs pages that were initially placed on normal LRU lists to the unevictable
list. `/proc/meminfo` continues to count those pages in `Cached`, but its
`MemAvailable` estimate uses active and inactive file-LRU pages. The diagnostic
now captures both file-LRU classes, total active/inactive, `AnonPages`,
`Shmem`, `Mlocked`, `Mapped`, and `PageTables`, which separates this rootfs
classification from the temporary anonymous mapping.

The v5 candidate
`build/out/mt6261-pe03-memory-v5/arch/arm/boot/Image` (1,804,864 bytes,
SHA-256 `65c1ce371e03ee4279deb664a9d1a3f8ba1a4ad08a7351c67acbed0969112e3e`)
passed LavTest twice in one actual Linux LavEmu guest. In the first run,
`Cached` stayed at 516 KiB while file LRU fell from 504 to 36 KiB and
`Unevictable` rose from 0 to 480 KiB. In the second, `Cached` stayed at
520 KiB while file LRU fell from 36 to 0 KiB and `Unevictable` rose from 480
to 520 KiB. `MmapCopy` and `MemFree` returned after each unmap. Both runs
received `ENOMEM` for order 7 and succeeded at order 6. The two-run result and
source references are in
`docs/evidence/product/pe03-memory-accounting-lavemu.json`.

This is a source-corroborated emulator explanation, not a physical memory
result. It does not establish why physical GUI v1-v4 failed, or whether the
physical system uses the same rootfs and reclaim path under the relevant
launch conditions. The HWA ramfs profile is not a product-home-screen memory
measurement.

## Focused SLOB initcall trace and matched no-PTY comparison (2026-12-26)

Patch 0025 adds an opt-in four-word record at reserved trace RAM `0x3100`.
It stores the most recently entered initcall sequence and function address;
the result word is `0xffffffff` until the initcall returns. The option is off
by default and was enabled only in the isolated emulator trace builds. LavEmu
now includes a decoded `initcall_trace` object in direct-image JSON when that
record's magic is present.

The instrumented SLOB image retained `CONFIG_LOG_BUF_SHIFT=14` and both PTY
subsystems. At 24,000,000 guest instructions it had not enumerated USB or
reached `/init`. The record identified sequence 73, `pty_init`, still active;
the final sampled PC was in `slob_page_alloc`. There was no guest exception.
This identifies the enclosing initcall, but does not establish allocator
corruption or a deadlock.

The diagnostic userspace is a direct USB-TTY command loop and does not use
pseudo-terminals. Two new isolated configs therefore disabled
`CONFIG_UNIX98_PTYS` and `CONFIG_LEGACY_PTYS`, keeping all other resolved
options matched while comparing SLOB and SLAB. Both guests completed the
actual `/init` and four-command memory profile through scripted USB in LavEmu:

| Metric | SLAB, no PTY | SLOB, no PTY |
|---|---:|---:|
| Image | 1,010,976 B | 1,002,656 B |
| Image SHA-256 | `c35f5ba17c7f9187aa0c56ab19a7042ce444dfed3ff758b45594ff2c9aa54053` | `c326532e15db04391aa511f1adb67332b0802549aae0d9e49f85f952f0cd94ea` |
| Guest instructions to completion | 3,110,304 | 4,718,138 |
| MemTotal | 2,988 KiB | 2,992 KiB |
| MemFree | 2,432 KiB | 2,560 KiB |
| MemAvailable | 2,176 KiB | 2,292 KiB |
| Slab / SReclaimable / SUnreclaim | 432 / 24 / 408 KiB | 0 / 0 / 0 KiB |
| KernelStack | 104 KiB | 104 KiB |

Both reported advancing guest uptime, four accepted serial commands, and no
USB transcript errors. The SLOB record ended at initcall sequence 90,
`deferred_probe_initcall`, completed with return 0; SLAB ended at sequence 93,
the same initcall and result. Host elapsed time (57.60 s SLOB, 38.69 s SLAB)
is emulator cost, not target performance. `/proc/meminfo`'s `Slab` fields are
not comparable across allocators as a direct total-allocation counter. These
synthetic profiles show that SLOB can reach userspace when PTY setup is
omitted, and that PTY setup is the observed boundary in the previous profile;
they do not prove PTY setup is intrinsically incompatible with SLOB or explain
the underlying allocator/model interaction. Neither no-PTY config is a
physical candidate, and these results do not replace `MEM-002`.

Build configs:

- `configs/mt6261_emulator_rtc_slob_trace_defconfig` — trace-only diagnostic.
- `configs/mt6261_emulator_rtc_slob_no_pty_defconfig` — SLOB guest profile.
- `configs/mt6261_emulator_rtc_slab_no_pty_defconfig` — matched SLAB control.

The guest JSON results are ignored build outputs:
`build/out/mt6261-emulator-rtc-slob-trace/initcall-trace-24m.json` (SHA-256
`f0b0c972390bbaa2a1caba5214a60b946dd248434526e84a6b45fb9d6571a8c8`),
`build/out/mt6261-emulator-rtc-slob-no-pty/memory-regression.json` (SHA-256
`05e0e4d20d15a83adc74da46025a6ca58dd862dcf47d46b947df8ca2c18f1481`), and
`build/out/mt6261-emulator-rtc-slab-no-pty/memory-regression.json` (SHA-256
`8be227f56a8a33cc73e57a6463790b2154672a61af7f8ed5a494aab6cfb51a4a`).

## Stage 1 matched physical candidates

Both images use the same 16 KiB log buffer and USB-007 settings. The
allocator is the sole independent configuration difference. Both exclude
PTYs for this comparison. The earlier small-log profile remains historical.

| Kernel | Image bytes | Text | Data | BSS | Linked span |
|---|---:|---:|---:|---:|---:|
| SLAB | 968960 | 891908 | 72700 | 48112 | 1017072 |
| SLOB | 968832 | 884464 | 72388 | 48016 | 1016848 |

The linked span differs by 224 bytes. Physical runtime data follows.
The legacy PTY code in `drivers/tty/pty.c` allocates two 256-line drivers.
In `tty_io.c`, registration walks each line without TTY_DRIVER_DYNAMIC_DEV,
potentially registering 512 nodes. Unix98 uses dynamic device registration
and DEVPTS_MEM. This is a concrete workload difference to isolate with a
Unix98-only trace profile. The active initcall record alone cannot distinguish
slow allocation from a stall. The existing no-PTY results do not justify
removing PTY support from the normal kernel.

## MEM-002 physical matched no-PTY comparison (2026-12-26)

Both RAM images enumerated as Linux gadget 0525:a4a6 and reached the serial
userspace. The SLAB session is
`build/out/mt6261-usb-slab-no-pty/hardware/linux-ram-20261226-125800`; the
SLOB session is
`build/out/mt6261-usb-slob-no-pty/hardware/linux-ram-20261226-130319`.
Configuration and image hashes remain those in the preceding table and
`docs/PENDING_HARDWARE_TESTS.md`.

| Runtime field | SLAB, no PTY | SLOB, no PTY | SLOB minus SLAB |
|---|---:|---:|---:|
| MemTotal | 3,024 KiB | 3,028 KiB | +4 KiB |
| MemFree | 2,596 KiB | 2,628 KiB | +32 KiB |
| MemAvailable | 2,340 KiB | 2,360 KiB | +20 KiB |
| Slab | 304 KiB | 0 KiB | not allocator-comparable |
| SReclaimable | 20 KiB | 0 KiB | not allocator-comparable |
| SUnreclaim | 284 KiB | 0 KiB | not allocator-comparable |
| KernelStack | 104 KiB | 104 KiB | 0 KiB |

In each run the repeated meminfo snapshot was unchanged. SLAB uptime advanced
258.82→282.71 s while GPT1 IRQ count advanced 25,947→28,424 and USB IRQs
148→312. SLOB uptime advanced 1,252.19→1,277.84 s while GPT1 advanced
127,016→129,829 and USB IRQs 148→308. Both zero-filled baseline txprobe
responses appeared exactly once in the raw USB IN byte streams as 64 `A`
bytes followed by 48 `B` bytes. These short runs establish successful no-PTY
runtime and advancing timers/IRQs for each allocator. They do not validate
PTY initialization, broad USB reliability, or long-term stability.

Terminal and USB trace hashes:

- SLAB terminal: `384c82a7c11e1560185205ec9414e040f29c94167c52d792ae99121b5001316d`
- SLAB USB trace: `da53aa0bac078949e184ef6e0d6dbce3da7a632381d082b93bfbbcadacb65993`
- SLOB terminal: `f5b6515e27510e7f503898d1043bf10843f7d22b3e2705eafa0217047ef1b0bf`
- SLOB USB trace: `c46a6a52e8a3de97e3d454f04fbcca05e0636f9ff9281566cded37c6e23f7e7a`

SLOB's physical MemFree was 32 KiB higher in this sample, with MemAvailable
20 KiB higher. The kernel Image was 128 bytes smaller; linked span differed
by 224 bytes. This modest measured advantage does not settle whether to keep
SLOB when PTYs are enabled. The PTY-enabled allocator comparison remains a
separate validation item.
