# MT6261 AHB cache feasibility

This is a source and prior-evidence review. It does not enable the controller
or establish Linux cache operation on hardware. The stable kernel and the
Phase 07 keypad image keep the external cache disabled.

## Evidence

| Finding | Evidence | Limit |
|---|---|---|
| The MT6261 has an AHB cache controller at `0xA0530000`; 16-bit control is at `+0`, operation is at `+4`, and enable mask at `+0x2c`. Region descriptors begin at `+0x1000`. | Pinned `references/re-mt6261/firmware/hal/mt6261.h:26,245–250`; reverse-engineering report `references/re-mt6261/MPU_RESEARCH.md:13–35`. | Static source and disassembly evidence; not a Linux driver contract. |
| Reverse engineering found one boot cache descriptor covering the 4 MiB bank-zero alias, with raw control `0xF000001B`, start 0, and `CACHE_EN` bit 0 set by the stock boot path. | `references/re-mt6261/MPU_RESEARCH.md:39–70`. | It describes reverse-engineered stock firmware code, not a safe policy for Linux PSRAM. Attribute encoding and memory effects are not independently resolved. |
| Legacy flash startup first clears the low two control bits and writes operation value 3. The flash firmware later programs an NOR cache region and may add a framebuffer region before enabling controller bits. | `references/re-mt6261/firmware/boot/start.S:63–70`; `references/re-mt6261/firmware/main.c:3627–3655`. | Operation completion, ordering and coherency have not been tested under Linux. The conditional flash policy is not the RAM-boot path. |
| RAM handoff explicitly requires cache control low bits clear. Host readback logs record `CACHE_CON=0x010c` and the stage checks `(CACHE_CON & 3) == 0`. | `tools/mt6261/lavos_boot.py:258–311`; `tools/mt6261/stage.c:77–81`; `docs/HARDWARE_BRINGUP_LOG.md:271–311`. | This verifies the control word and stage guard, not the controller's complete internal state. |
| ARM7EJ-S has no conventional CP15 cache/MMU interface in this port. Its Linux CPU hooks use the cacheless ARMv4 function table; barriers currently reduce to compiler barriers for this uniprocessor, uncached configuration. | `patches/0004-arm-add-cacheless-arm7ejs-cpu-support.patch`; `arch/arm/mm/proc-arm7ejs.S`; `arch/arm/include/asm/barrier.h`. | Safe only under the current unbuffered assumptions. These hooks cannot maintain the MT6261 AHB cache. |

The legacy cache register window is also denied by the legacy debug utility's
register-write policy. Do not use a general register tool to probe it.

## Linux implications

The current configuration makes the RAM Image, kernel data and PIO USB buffers
operate with the external cache off. The kernel's architecture code therefore
has no tested AHB-cache clean/invalidate implementation. Enabling the stock
4 MiB region would potentially make PSRAM accesses cacheable, while Linux's
ARM7EJ-S cache hooks still behave as cacheless hooks. That is not a safe
combination for mutable data, executable relocation or future DMA.

The present UDC uses PIO for FIFO traffic, but that does not establish
coherency for a future DMA-capable USB path or SD/MSDC driver. A broad PSRAM
cache region could leave stale CPU lines or stale device-visible memory unless
the operation register and all relevant ownership transitions are understood.
It may also alter timing and memory pressure in ways not yet measured.

The existing Linux image deliberately has no controller enable code. No cache
register experiment is proposed by this report.

## Gate for a future cache experiment

Before any Linux enablement, obtain authoritative or directly verified
documentation for region attribute encoding, line size, operation values,
completion/status semantics, ordering, and interaction with `EMI_REMAP`.
Then implement a narrowly scoped cache policy and explicit maintenance
callbacks, with a cache-disabled recovery configuration. Validate memory
patterns, executable-copy visibility, PIO USB traffic and interrupt/scheduler
stability before considering any DMA path. Measure gains on hardware; the
legacy flash cache policy is not a performance claim for Linux.

## Result

**State: `BLOCKED` for Linux cache enablement.** Existing evidence supports
keeping the controller disabled. Host validation of the cache-disabled kernel
continues; no hardware claim about Linux cache operation is made.
