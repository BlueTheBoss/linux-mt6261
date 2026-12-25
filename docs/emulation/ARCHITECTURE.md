# LavEmu architecture decision

Status: interim decision for E02–E04. Reassess at the E04 gate.

## Decision

Use the installed Unicorn Engine 2.1.4 CPU backend with a LavEmu-owned
MT6261 system, memory bus, interrupt controller and peripherals. Begin with a
headless Python driver and `unicorn` Python bindings. Use the pinned Capstone
Python distribution 5.0.9 for bounded disassembly and instruction-policy
checks (its engine reports API 5.0.7). Do not vendor either
dependency. Pin the versions in `requirements-emulator.txt`.

The installed Unicorn 2.1.4 exposes an ARM926 model but no ARM7EJ-S model.
ARM7EJ-S and ARM926EJ-S both implement ARMv5TEJ, so ARM926 is useful for
instruction execution, but it is not an ARM7EJ-S identity. ARM926 also has an
MMU and CP15 system controls that the target does not. LavEmu traps and reports
guest CP15 operations rather than allowing them to change guest policy.
Current actual-kernel runs establish useful compatibility for the executed
ARM-state path, not complete equivalence: banked state, reset behavior,
undefined/abort exceptions, Jazelle state, unaligned accesses, cache effects,
and interrupt corner cases need targeted tests against ARM7EJ-S documentation
and kernel paths. A focused host test now checks Unicorn's SVC/IRQ/FIQ banked
SP/LR/SPSR and FIQ R8–R12 behavior. That verifies the selected backend's
register banking only; it is not an independent ARM7EJ-S conformance test.

The LXF1 userspace receive parser also has a freestanding ARMv4T component
probe (`emulator/tests/test_lavxfer_arm.py`). It cross-compiles the actual C
parser with the installed bare-metal compiler, loads the resulting code into
the target PSRAM map, and executes a fixed DATA frame plus exact retransmission
under the same ARM926 backend. The probe verifies code generation and this
parser path in emulation only; it has no Linux ABI, libc, TTY, or USB device
semantics and is not physical ARM7EJ-S evidence.

## Alternatives reviewed

| Option | Finding | Decision |
|---|---|---|
| QEMU system mode | QEMU documents TCG support for ARMv5 A-profile, but has no MT6261 board model. No `qemu-system-arm` binary or local QEMU source is installed in this environment. A custom machine would still need the MT6261 bus, IRQ, timer and device models. | Reassess as a future CPU/system backend when its source or binary is available. Do not claim QEMU was tested locally. |
| Unicorn | Installed Python package version 2.1.4; exposes ARM CPU emulation and memory/instruction hooks, but it is a CPU framework, not a full system. License reported by upstream as GPL-2.0. | Use for first custom system model, with strict unsupported-feature trapping and version pinning. |
| Renode | No local installation or source tree found. MT6261 model availability is not established. | Do not make it a dependency; revisit only with evidence of a usable model or integration path. |
| Ghidra / Rizin / radare2 | No local executable found. Capstone 5.0.9 Python bindings (engine API 5.0.7) and ARM binutils are available. | Use Capstone/binutils for targeted analysis. Do not claim Ghidra decompilation. |
| Custom CPU interpreter | Unnecessary while Unicorn provides ARM translation and instruction execution. | Reject for the main CPU; only use small reference models for specific tests. |

Sources reviewed 2026-12-25:

- QEMU ARM system documentation: <https://www.qemu.org/docs/master/system/target-arm.html>
- QEMU TCG Arm emulation documentation: <https://github.com/qemu/qemu/blob/master/docs/system/arm/emulation.rst>
- Unicorn project and license statement: <https://www.unicorn-engine.org/>
- ARM7EJ-S CPU/instruction references linked from
  [CPU compatibility](../CPU_COMPATIBILITY.md).
- Arm, [ARM7EJ-S Technical Reference Manual (DDI 0214)](https://support.arm.com/documentation/ddi0214/b/introduction/arm7ej-s-processor-architecture?lang=en): ARMv5TEJ core architecture and processor-specific behavior.
- Arm, [ARM926EJ-S Technical Reference Manual (DDI 0198E)](https://documentation-service.arm.com/static/5e8e3d1088295d1e18d3a9b2): ARM/Thumb and v5TEJ instruction support, plus the ARM9 MMU/coprocessor system differences. Chapter 1, §1.1, pp. 1-2 onward.

The QEMU pages establish broad Arm-version support, not an exact ARM7EJ-S
system model. The local Unicorn Python bindings expose ARM926/946/1026 and
later CPU constants, but no ARM7EJ-S/ARM7 model. The ARM manuals confirm the
shared ARMv5TEJ ISA while also documenting ARM926's MMU and CP15 system
components. The selected backend remains a practical ISA-execution candidate;
system behavior is isolated behind LavEmu policy and still requires fidelity
tests. Neither the current actual Image run nor the shared ISA establishes
electrical timing or physical peripheral behavior.

## Layering

```text
LavEmu CLI / headless test runner
  ├─ deterministic event scheduler and test-result writer
  ├─ target memory map and sparse MMIO bus
  ├─ CPU adapter (Unicorn ARM state, strict target feature policy)
  ├─ MT6261 models: CIRQ, GPT, USB, MSDC, LCD/SIF, KPD, RTC, GPIO, WDT
  ├─ virtual NOR image and disposable SD images
  └─ serial, framebuffer and keypad host adapters
```

Each device model owns its documented registers and side effects. Unknown
addresses or access widths fail closed and include the current PC, CPSR,
read/write width and value. Register behavior is not copied blindly from the
Linux driver: where possible, expected behavior comes from independent legacy
firmware reports or protocol fixtures.

## Boot modes

1. **Direct Image boot:** load the existing raw ARM `Image` at the audited
   address, set entry registers/ATAGs to the existing contract, and identify
   this as direct boot.
2. **SYSRAM stage boot:** load the audited 556-byte stage and package into
   their documented volatile locations, execute the stage, and observe its
   validation/copy/handoff. This validates stage code under the emulator, not
   BROM protocol compatibility.
3. **Virtual NOR boot:** only after E08, use a disposable flash image and
   separately modeled boot stages/GFH. Never map host physical devices.

The stock firmware dump in the pinned submodule contains device-unique
NVRAM. LavEmu must not copy the dump into build outputs or generated images.
Static analysis should operate on documented code ranges and exclude the
FTL/NVRAM region unless a task explicitly requires a private local analysis.

## Timing and determinism

The initial engine will count retired instructions at `emu_start` boundaries
and advance virtual devices in deterministic quanta. This is not a physical
clock-rate model. Timer values, interrupt cadence and wall-time performance
will be labeled as emulated/abstract until calibrated from evidence. Headless
tests must use explicit event schedules and timeouts, not wall-clock sleeps.

## Fidelity and acceptance gates

- CPU execution must be real target ARM instructions, not an instruction
  script or canned output.
- Guest-visible PSRAM is capped at 4 MiB; the active Linux config advertises
  `0x003fb000` bytes. Preserve the distinction between physical capacity and
  configured usable range.
- SYSRAM is separately mapped from the linker-defined `0x70000000` window;
  the 44 KiB/52 KB documentation discrepancy remains visible.
- NOR starts erased unless a user-selected virtual image is supplied; default
  behavior has no stock dump and no host-device access.
- Peripheral status is classified `EMULATOR_VALIDATED` only after actual
  guest code exercises the model and positive/negative tests pass.
- No emulator result is promoted to `HARDWARE_VERIFIED`.
