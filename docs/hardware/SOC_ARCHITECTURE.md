# MT6261 SoC and CPU architecture

## Target identity and scope

The project target is the Lava A3 variant recorded by the legacy project as
board tag `LAVA61M_2432_11C_HW`; the pinned firmware report also names stock
build `LAVA_A3_032_024_V3.0_M017_20191107_ENG_IN`. Historical protocol evidence
identified HW `6261:8000`, SW `CB01:0001`, BROM `05`. A read-only physical
BootROM identification session on 2026-12-26 independently returned HW
`6261:8000`, SW `CB01:0001`, BROM `05`; its 16-byte response is recorded at
`build/out/live-001/bootrom-identification-full.bin` (SHA-256
`952f4dca3be37deed02ade7b4bdbca5d2eb1b0c260b5dbd9d8e1acb7bfcfefc9`). This
proves identification only, not RAM loading or Linux execution. The earlier
session with no completed handshake remains historical evidence.

The pinned legacy source reports an ARM7EJ-S CPU and ARMv5TE compiler target.
Linux's audited kernel instruction path is ARM-state, soft-float and NOMMU.
ARM7EJ-S implements ARMv5TEJ; Thumb is present, but executing Thumb in this
particular kernel path is not assumed from the CPU name. See
[CPU compatibility](../CPU_COMPATIBILITY.md) for the Linux 3.18.140 path.

## Core versus SoC facilities

The ARM7EJ-S target has no conventional core CP15 interface in the reviewed
CPU references. MT6261 has separate SoC bus cache and MPU blocks at reported
MMIO bases `0xA0530000` and `0xA0540000`. These are not ARM CP15 operations and do not supply a conventional MMU.
The current GUI development defconfig keeps the external cache disabled. A
separate F-next physical artifact identifies AHB cache as enabled and records
a successful cold boot; that run does not measure cache speedup or close DMA
coherency and peripheral-interaction gates. See
[the F-next physical evidence](../evidence/optimization/campaign-f-next-physical.json)
and [cache feasibility](../CACHE_FEASIBILITY.md).

Avoid assuming that a generic ARM926 model is architecturally identical to
ARM7EJ-S. LavEmu can use an ARMv5TE-capable backend only with explicit target
policy that rejects unsupported CP15/cache/MMU operations and tests exception
and banked-register behavior.

## Clock and peripherals

Legacy source names a 26 MHz crystal and GPT4 counter nominally 26,041 ticks
per millisecond. Actual active PLL/peripheral clock rates are not established
for every boot mode. Clock-gate aliases and the source-level timer values are
listed in [register map](REGISTER_MAP.md); emulator time must be labeled
abstract until independently calibrated.

## Unresolved architecture details

- Exact reset-state ARM mode and registers for every BootROM/stock/custom-DA
  path; the verified Linux RAM handoff is separately documented.
- Whether each compiler/kernel path uses Thumb instructions after entry.
- ARM7EJ-S exception LR/SPSR details for all data abort, prefetch abort,
  undefined and SWI cases under Linux.
- External AHB cache write posting, maintenance, aliasing and DMA coherence.
- Full set of integrated memory regions and radio/DSP reserved areas.
- Which board revisions share this register map and panel population.

Evidence: pinned legacy README and source at `630d5e3652751ba615e855f7d25c2177e86890c7`,
Linux architecture audit in `docs/CPU_COMPATIBILITY.md`, and historical
hardware sessions in `docs/HARDWARE_BRINGUP_LOG.md`.
