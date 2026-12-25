# LavEmu kernel execution evidence

## Direct Image probe

The bounded direct-image probe loaded the existing target raw Image into
guest PSRAM at `0x8000`, wrote the existing CORE/MEM/NONE ATAG list at
`0x2000`, and entered ARM/SVC with IRQ/FIQ masked and the project machine
ID/ATAG pointer. This mode bypasses BootROM, USB, and the SYSRAM loader.

Command from the repository root:

```sh
PYTHONPATH=emulator python3 -m lavemu direct-image \
  build/out/mt6261-usb-serial/arch/arm/boot/Image --instructions 100000
```

Observed bounded host runs on 2026-12-25:

- Image: 977,504 bytes, SHA-256
  `d2634e70d839f90691a480fa0d69893303060d0c4500a4c39a21ba39d5e7803a`.
- Unicorn ARM926 candidate with CP15 guard; 100,000-instruction budget.
- At 100,000 instructions, the trace at `0x3000` contained magic
  `0x4c415654`, version 1, checkpoint 4, `r0=0`, `r1=0x4c415631`,
  `r2=0x2000`, and software CPU ID `0x4c415637`. Checkpoint 4 is the first C
  marker in `start_kernel()`. The guest wrote `PMU_KPLED_CON0` 3 then 0.
- At 1,000,000 instructions, guest execution progressed through
  `mt6261_init_cirq()` and GPT register setup. Trace checkpoint 6 was written
  (`CIRQ initialized`); MMIO included CIRQ mask writes, GPT clock enable,
  GPT1 stop/prescaler/match/repeat configuration, and GPT4 start. The trace
  still held expected ABI and CPU IDs. The model then stopped at the
  instruction budget. No GPT ticks or IRQ exception delivery are implemented.
- The 100,000-instruction run took about 0.74 host seconds; the 1,000,000
  run took about 7.07 host seconds. These are host measurements, not target
  timing.

This is genuine execution of the target Linux ARM Image in an emulator. It is
not hardware evidence and does not establish target CPU fidelity. CIRQ and a
static GPT initialization subset are now modelled; timer progression and IRQ
delivery are not. Scheduler dispatch, USB/MMC, later initcalls, and userspace
remain unverified in LavEmu. Current MMIO behavior is intentionally sparse;
unknown accesses stop the guest. The direct-image path does not test the
stage's CRC/copy/handoff code.

Do not interpret the checkpoint as a complete kernel boot. Next emulator
gates are CPU mode/exception tests, strict device event scheduling, CIRQ/GPT
models and repeated checkpoint evidence. The existing hardware milestone is
separate in `HARDWARE_BRINGUP_LOG.md`.
