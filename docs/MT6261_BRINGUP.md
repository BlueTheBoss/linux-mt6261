# MT6261 raw Image bring-up

Baseline Linux 3.18.140, upstream `6b1ae527b1fdee86e81da0cb26ced75731c6c0fa`.
Patches 0004 and 0005 add a dedicated ARM7EJ-S processor record and an MT6261
machine description. The persisted configuration is
`configs/mt6261_minimal_defconfig`. This is an initial uncached,
uniprocessor configuration using ARM state and soft-float EABI. The build
produces a raw `Image`. The active Phase 4.1 config attempts CIRQ and GPT
bring-up. `CONFIG_MT6261_IRQ_GATE` restores the diagnostic stop with IRQ
and FIQ masked. See [core bring-up](CORE_BRINGUP.md).

```sh
make mt6261-audit JOBS=4
```

Install the [pinned toolchain and host dependencies](toolchains/README.md)
first. The command builds `build/out/mt6261/arch/arm/boot/Image`, `vmlinux`,
a separate SYSRAM stage and a staging package. The audit exports disassembly,
ELF sections and size data under `build/out/mt6261/handoff/`. It verifies
the raw binary against the ELF before generating the package. The default
`make build` remains the AT91 reference build.

## Provisional memory map

All end addresses are exclusive. The linker and audit validate the layout
against the configured bounds. The physical ranges still require independent
testing on the Lava A3 in its actual RAM boot state. The evidence for the
bank mapping and capacity is the pinned legacy [hardware ledger](HARDWARE_EVIDENCE.md),
MEM-1/2/4. The sparse legacy probes do not establish a contiguous Linux
allocation or exclude additional board reservations.

| Range | Phase 2 use |
|---|---|
| 0x00000000–0x00001000 | Exception vector page |
| 0x00001000–0x00002000 | Exception stub page |
| 0x00002000–0x00003000 | Fixed ATAG page |
| 0x00003000–0x00004000 | Diagnostic record, seven 32-bit words |
| 0x00004000–0x00008000 | Remaining low reservation |
| 0x00008000–`_end` | Raw Image and linked zero-initialized span |
| 0x00200000–end of package | Temporary PSRAM staging, needed until the stage jumps |
| 0x003fb000–0x00400000 | Legacy top 20 KiB excluded from ATAG_MEM |
| 0x70008800–0x7000b000 | Separate SYSRAM stage, status word at 0x7000a800, stack above status |

The machine reserve hook protects the whole low 32 KiB before bootmem
allocation. Linux reserves the linked kernel and BSS independently. The
temporary source package is disposable after the jump and must not be used
as a kernel resource. The linker requires low vectors, the provisional RAM
size and a raw entry at 0x8000. The boot head bounds the ATAG read to eleven
words and only accepts the generated CORE, MEM and NONE sequence. This
prevents accepting an alternate memory map by accident. No initrd or NOR
region is advertised.

## CPU, exception and ELF review

The loader enters ARM/SVC with IRQ and FIQ masked. The kernel repeats that
mode setup and validates registers `r0=0`, `r1=0x4c415631` and
`r2=0x2000`. The machine ID and software CPU ID `0x4c415637` are
project-local. Neither encodes a measured CP15 value. The kernel identifies
ARMv5TEJ explicitly and avoids the generic extended-ID CP15 probe. The
compiler targets ARMv5TE and uses ARM7TDMI scheduling as a fallback
because the pinned GCC rejects `-mtune=arm7ej-s`. The kernel uses the
upstream cacheless v4 helpers with core CP15 disabled. Compiler barriers
cover the initial uncached, single-core experiment only. They give no
guarantee about external write posting or DMA visibility.

The raw entry uses no stack until the data/BSS setup is complete and
`__mmap_switched` loads the boot stack. It records the CPU ID before
branching to `start_kernel`, whose first C checkpoint uses the reserved
RAM record. ARM7TDMI's upstream late data abort and legacy prefetch abort
paths are initial candidates for ARM7EJ-S. Static review checks the linked
vector and stub VMAs, their page bounds, the entry and processor/machine
symbols, and searches disassembled instructions for CP15, other coprocessor
operations and later-ISA instructions. ELF inspection complements that
scan. Neither substitutes for proving instruction visibility, banked
exception state, fault return addresses or ARM/Thumb behavior on the board.
The IRQ gate avoids exercising CIRQ, GPT or the generic IRQ dispatch.

## Operational gates

1. Verify SYSRAM entry, usable PSRAM extent and aliases, watchdog/power
   state, and cache-off remap state from an authorized RAM session.
2. Establish a bounded host-to-PSRAM transfer and a RAM diagnostic readback
   path. The existing legacy SYSRAM upload alone does not provide either
   operation for this Linux package. See [boot architecture](BOOT_ARCHITECTURE.md).
3. Confirm a new trace from the current session with the expected handoff
   values, CPU token and `start_kernel` checkpoint. Preserve its raw bytes
   and hardware metadata before bringing up CIRQ and GPT.

Host compilation and ELF inspection are separate from device execution.
No device USB interface was accessible in the build environment. The
physical map, cold PSRAM setup, transport, runtime exceptions and the
`start_kernel` PSRAM trace remains unverified on hardware. The raw-entry LED
and separate LED-off marker at the first C checkpoint in `start_kernel()`
have both been observed. Execution after that marker remains unverified.

Phase 4 LCD and printk work is tracked in
[LCD early console](LCD_EARLY_CONSOLE.md). The present machine code still
parks in `init_IRQ()` before Linux's normal `console_init()` call. A native
boot console must register before that gate and preserve it; panel output
and printk rendering are not yet hardware-tested.

## Host measurements

Measured with the pinned GCC 16.2.0 and Binutils 2.47.20260726. The
raw image and stage passed `make mt6261-audit`. The AT91 reference rebuilt
with the expanded patch series and matched the Phase 1 ELF, Image and
zImage SHA-256 digests. The processor is classified
as ARMv5TEJ by the port. The ELF reports ARMv5TE, Thumb-1 compatibility and
soft-float EABI, with no VFP use attribute. The initial compiler selection
failed on `-mtune=arm7ej-s`. The initial ELF also inherited a VFP
assembler attribute from generic EABI flags. The final CPU patch uses
the supported scheduling fallback and omits that assembler flag for
this core. The legacy linker still emits a warning about an RWX
load segment. This NOMMU image offers no memory protection guarantee.

| Artifact or metric | MT6261 | Phase 1 AT91X40 |
|---|---:|---:|
| GNU size text | 744,024 B | 794,356 B |
| GNU size data | 65,576 B | 67,412 B |
| GNU size BSS | 43,740 B | 50,476 B |
| Raw Image | 816,288 B | 866,432 B |
| Linked kernel span | 859,844 B | 916,228 B |

The native Image is 50,144 bytes smaller (5.8%). The configurations and
platforms differ, so this is an artifact comparison. Phase 3.6 diagnostic
markers add 44 bytes of text; the native ELF still links
`start_kernel` at 0x000b6808 and `_end` at 0x000d9ec4. The 32-byte vector
section and 684-byte stubs fit the reserved pages. The original Phase 2
SYSRAM stage was 488 bytes. Phase 3.6’s normal diagnostic-aware stage is
556 bytes after adding an LED clear immediately before the kernel branch;
the selected stop variants also remain within the status-word bound. The
staging package is 816,304 bytes, ending at 0x002c74b0.
The two simultaneously occupied PSRAM image ranges total 1,676,148 bytes
before the low reservation, gaps, kernel allocations or transport buffers.
This is static storage accounting. Usable PSRAM and runtime headroom
remain unmeasured.

Native raw Image SHA-256:

```text
c7d43ac5dd332815380fe1e110570e257be8a3b0434d799b21c79b53fea34914
```
