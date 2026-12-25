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
  (`CIRQ initialized`).
- The separate `mt6261_emulator_defconfig` disables the physical diagnostic
  LED busy-loop while preserving trace writes. With that image, a 5,000,000
  guest-instruction budget observed 464 virtual GPT events and 461 injected
  IRQ entries, without an emulator fault. At the budget boundary PC was
  `0x00046e4c`, inside `kstrdup`; trace stage 7 remained the latest value.
  This does **not** establish scheduler progress, completed initcalls, or
  userspace execution. The prior pulse-enabled image spent much of the same
  budget in its deliberate LED delay loop.
- GPT events are an accelerated deterministic test profile: one tick is
  injected per configured number of guest instruction callbacks (default
  10,000), and each event is labeled virtual 10 ms. This is not a silicon
  clock model or target-rate estimate. IRQ injection exercises the guest
  vector path under Unicorn; it is not evidence of ARM7EJ-S silicon fidelity.
- A 10,000,000-instruction run with trace-write capture recorded stages
  `1, 3, 4, 6, 7, 10, 11`. In the tracked kernel patches, stages 10 and 11
  are writes from `rest_init()` and entry to `kernel_init()`, respectively.
  Stage 12 is after `kernel_init_freeable()` and was not observed within this
  budget. At this point kernel thread creation and entry to `kernel_init()`
  executed, but rootfs setup completion and the first `/init` attempt did not.
  The later SVC-routing run below advances this boundary. Sparse PC samples
  also visited allocator, scheduler,
  sysfs/TTY, and VFS functions; they are instruction-location samples, not
  proof that those subsystems reached an acceptance condition.
- A 20M-budget run reached the UDC-enter marker (stage 64) at instruction
  17,234,537, then stopped at `0xA0010324` from guest PC `0x000b4d48`. The
  legacy USB source documents this as a 32-bit CTL1 CLR write with bit 2
  enabling the USB clock. LavEmu now accepts only that exact write and records
  it in the hardware specification as `LEGACY_IMPLEMENTATION`; this is not a
  measured clock state. The rerun then faulted on an unmapped 32-bit read at
  `0xA0170140`, from the UDC UPLL setup. The pinned legacy header declares
  `UPLL_CON0` at that address as 16-bit and legacy cold USB init sets bit 0
  using that definition. The tracked Linux UDC patch uses 32-bit `readl` /
  `writel`. The mismatch is documented; no 32-bit read semantics or adjacent
  register behavior have been invented. With the isolated 16-bit candidate,
  the same 20M budget passed UPLL setup and next stopped at unmapped 32-bit
  access `0xA0900240` from `pullup()`. Legacy firmware declares this as the
  32-bit `USB_CTRL_CON`; bit 0 is D+ pull-up and bit 5 is `NULLPKT_FIX`.
  LavEmu now models only those documented bits, with a synthetic reset value
  of zero. Physical Linux USB enumeration is a separate historical observation
  and does not independently validate emulator reset assumptions. The next
  guest access was the 32-bit read at `0xA09108C4`. Legacy declares this as
  `USB_PHY_CON4` and cold USB init clears bit 15; `USB_PHY_CON0` at
  `0xA09108C0` has bit 11 set in that same sequence. LavEmu models only these
  documented width/bit operations. Their reset values remain virtual
  assumptions. A 17.3M-instruction run passed the startup sequence and
  captured stage 66 (`CTRL_READY`) and stage 67 (`PULLUP`) with no emulator
  error. This only proves the guest completed its local UDC startup path under
  the no-host virtual profile; it does not prove USB bus reset, EP0, or Linux
  gadget enumeration. The next run extends the kernel-init budget.
- The 100,000-instruction run took about 0.74 host seconds; the 1,000,000
  run about 7.07 seconds; and the 5,000,000 run about 49.19 seconds. These
  are host measurements, not target timing. The 10M instrumented run took
  about 102.09 host seconds.

This is genuine execution of the target Linux ARM Image in an emulator. It is
not hardware evidence and does not establish target CPU fidelity. A limited
CIRQ/GPT model produces deterministic virtual ticks and injected IRQ entries;
it is not a physically calibrated timer. The later run below updates the
kernel-init/userspace boundary. At the time of this run USB/MMC host
transactions were unmodeled; later EP0/EP1 guest results are below. Current
MMIO behavior is intentionally sparse; unknown accesses
stop the guest. The direct-image path does not test the stage's
CRC/copy/handoff code.

Do not interpret the accelerated timer count as physical timing or hardware
evidence. The existing physical hardware milestone is separate in
`HARDWARE_BRINGUP_LOG.md`.

## SVC routing and first bFLT syscall path

The exception hook initially treated Unicorn's ARM interrupt number 2 as a
fatal exception. A bounded 25M-instruction run stopped at `0x000dc064` with
CPSR user mode and `svc #0`, and the saved ABI registers identified syscall
number 21. Inspection of the embedded `/init` showed that this is its first
`mount(NULL, "/proc", "proc", ...)` call. Its bFLT text had been loaded over
reclaimed `.init.text` storage after Linux's `free_initmem()`; the matching
instruction bytes and ARM user-mode state confirm that this address is now
guest process text, not a live kernel function.

The emulator now implements the ARM SVC exception entry needed by the guest:
it saves the old CPSR in banked SPSR_svc, sets LR_svc, and transfers control to
the guest low vector at `0x8`. It does not implement syscall return values
itself; Linux executes the real vector, dispatch and return code. A focused
ARM test verifies user → SVC vector → user return.

The target Image was rerun with an 18,000,000-instruction budget:

- Actual guest executed 18,000,000 instruction callbacks in 184.24 host
  seconds; this is not target timing.
- Linux trace writes included stage 12 (`kernel_init_freeable()` complete)
  and stage 13 (the `/init` execution attempt).
- Five SVCs entered the guest vector: three `mount` calls (syscall 21),
  `open` (5) for `/dev/ttyGS0`, and `write` (4) of the startup greeting.

## Scripted host EP0 enumeration

The guest gadget's initial GET_DESCRIPTOR run exposed a Linux UDC bug: after
EP1 was selected during configuration, `ep0_send()` used the currently
indexed endpoint rather than selecting EP0. Patch 0024 now writes endpoint
index 0 before programming/transmitting each EP0 response. This finding came
from the guest's actual MMIO sequence under LavEmu; it is not a claim that the
physical controller failed in this way. The patch preserves the prior
endpoint-index selection for EP1 and does not change the existing normal
hardware configuration's UPLL width setting.

With patch 0024 applied, the isolated emulator image was built and audited:

- Configuration: `configs/mt6261_emulator_defconfig`.
- Raw Image: 977,504 bytes, SHA-256
  `63a6aae9906535d7bfe681a224c4f4721535907193cdc13ceaf3e5814bf69d81`.
- ELF text/data/BSS: 901,652 / 73,028 / 48,336 bytes.
- Host audit: kernel entry `0x8000`, linked RAM end `0x00102730`, stage 556
  bytes; target ARM/layout checks passed.
- Command: `PYTHONPATH=emulator python3 -m lavemu direct-image
  build/out/mt6261-emulator/arch/arm/boot/Image --instructions 18000000
  --usb-host-enumerate`.
- Result JSON: `build/out/mt6261-emulator/logs/usb-enumeration-0024.json`,
  SHA-256
  `5ba00bf6d81a55d4aab347d01f32d76a146f36ecbe19a5991e019178ad2592cc`.
- Guest executed the full 18,000,000-instruction budget in 189.56 host
  seconds, with 1,764 accelerated virtual GPT ticks and 1,773 injected guest
  IRQ entries. This is not target-time performance.
- The host script sent a device-descriptor GET, SET_ADDRESS(1), configuration
  descriptor GET, SET_CONFIGURATION(1), and GET_CONFIGURATION. All five
  completed from guest-produced endpoint data/state and passed checks. Device
  descriptor bytes identified `0525:a4a6`; the 32-byte configuration exposed
  the Linux serial gadget's two EP1 bulk descriptors; configuration readback
  returned 1.
- Linux reached trace stage 13 (`/init` execution attempt), and actual bFLT
  code entered Linux's syscall vector for mount/open/write. The scripted host
  does not ACK EP1 IN packets or supply EP1 OUT data. Therefore this result
  does not demonstrate a returned serial greeting, interactive shell, bulk
  transport, physical enumeration, or ARM7EJ-S hardware behavior.

The focused emulator test suite now passes 29 tests, including positive and
negative device-identity checks and deferred SET_ADDRESS validation. Repeat
the full deterministic run with the command above; the CLI exits nonzero if
the start-kernel checkpoint or the complete EP0 sequence is missing.

## Gadget serial command and payload exchange

The scripted host ACKs guest EP1 IN packets and injects `help\n`, then three
`txprobe\n` lines only after each guest response and prompt. It runs the same
Linux serial init; it does not synthesize returned responses. A 22M
instruction run completed all four exchanges and the guest returned full help
text plus each exact 112-byte A/B probe response:

- Earlier one-command capture:
  `build/out/mt6261-emulator/logs/usb-serial-command-test.json`, SHA-256
  `f2c8cadca85c49faccb379ab874c6e89c02e7010c6e08969feef185fe15dd68f`.
- Post-run audit:
  `build/out/mt6261-emulator/logs/usb-serial-command-test-audit.json`, SHA-256
  `d9ff939584dd49265dac8f18498f3099c83c3f6f1562778819f2788b1a410b56`.
- Four-command stress capture:
  `build/out/mt6261-emulator/logs/usb-serial-stress.json`, SHA-256
  `e79924b590e0bfa3742dae1935344a95edb01f5ed2189d0dcc30c838f54df3e0`.
- Stress result: four commands verified, one `help\n` and three
  `txprobe\n` packets delivered. Each probe response contained exactly 64
  `A` bytes followed by 48 `B` bytes, in order, and returned to the prompt.
  The guest run took 243.65 host seconds and counted 2,164 accelerated virtual
  ticks; these are not target timings.
- An earlier capture under the same model omitted the `ledon ` token. This
  discrepancy was not reproduced by the three-probe run and remains an
  unresolved repeatability/model-timing concern.

Repeat this gate with:

```sh
PYTHONPATH=emulator python3 -m lavemu direct-image \
  build/out/mt6261-emulator/arch/arm/boot/Image --instructions 22000000 \
  --usb-host-serial
```

The CLI exits nonzero unless the kernel checkpoint, all EP0 requests, the
guest greeting/help exchange, and all three complete probe responses pass.
EP1 timing is scripted and is not a validated silicon timing model. Physical
USB reliability remains unverified.

## EP1 delayed-completion race stimulus

The `--usb-host-serial-race` profile separates a scripted host's EP1 IN ACK
from the Linux completion IRQ: the virtual host clears the modeled
`TXPKTRDY` state, retains the completion status, and delays CIRQ source 25 by
512 guest instructions. The delay is a deterministic ordering stimulus, not a
measured MT6261 latency. It runs the actual Linux Image and userspace serial
init; the transcript oracle still checks exact `help` and 112-byte A/B
responses.

The current `mt6261_emulator_defconfig` guest was rebuilt after the prepared
UDC source update. `arm-none-eabi-objdump` confirms the generated
`ep1_kick_in()` checks the `in_flight` byte and returns before using the
request's `actual` offset. Static/layout audit passed for its 977,504-byte
Image, SHA-256
`fa3e8eeba36e8183d04fb99206e78d419775bcf6858cbd7f2a2ca615d7087cf2`.

With the delayed-completion profile, the actual guest enumerated, exchanged
four commands and completed all 20 ACKed IN packets. The model recorded 19
delayed completion IRQs, no guest fault, and no transcript integrity errors;
the test stopped at 17,768,210 instructions. Host-only elapsed time was
192.02 seconds. The ignored JSON capture is
`build/out/mt6261-emulator/usb-ep1-race-guarded.json`, SHA-256
`c6bd66497a64970b59dc4b00f216acde9dc3c7421d0455d18080c87dc996adb6`.

Run the regression with:

```sh
PYTHONPATH=emulator python3 -m lavemu direct-image \
  build/out/mt6261-emulator/arch/arm/boot/Image \
  --instructions 22000000 --instructions-per-tick 10000 \
  --usb-host-serial-race \
  > build/out/mt6261-emulator/usb-ep1-race-guarded.json
```

This validates the guest request path against a synthetic delayed IRQ window.
It does not prove that the modeled timing matches hardware, reproduce the
physical duplicate defect, or establish that patch 0021 fixes it on silicon.
USB-007 remains `HARDWARE_PENDING`.

### Matched unguarded control

To check that the stress profile can detect the source-level failure, an
isolated copy of the prepared kernel tree was built after reversing only patch
0021. The tracked patch series and normal prepared tree were untouched. Both
images used the same `mt6261_emulator_defconfig`, generated initramfs, toolchain
and remaining patches:

| Build | Image SHA-256 | Guest result |
|---|---|---|
| Guarded, patch 0021 present | `fa3e8eeba36e8183d04fb99206e78d419775bcf6858cbd7f2a2ca615d7087cf2` | Four commands, 20 ACKed IN packets, no integrity errors. |
| Matched unguarded control | `bf79a6e39374270294fc9f782d1fbb1a12a1c31ac9b5fd634d9e90709e72381a` | Enumeration completed, but the `help` transcript failed: the same `Commands: help ...` response began in two separate acknowledged IN packets. |

The unguarded run used the same 512-instruction delayed-IRQ profile and
reached the init execution attempt at 22,000,000 guest instructions. Its
capture is `build/out/mt6261-emulator/usb-ep1-race-unguarded-matched.json`,
SHA-256 `3b10e606138c3e2348cc696f35ead1f55a7725d3972445b23ce9c4833507f7cd`.
The earlier saved Image at `build/out/mt6261-usb-serial/` is not a valid
control because it stopped at the GPT checkpoint before USB initialization;
it was excluded from this comparison.

This paired result shows the model exercises the guard's intended software
window. The IRQ delay remains synthetic, and the modeled FIFO/ACK semantics
are not independently established for MT6261 silicon. Physical USB-007 is
still required before treating the candidate as a hardware correction.

The delay is configurable for emulator sensitivity runs with
`--usb-ep1-completion-delay`, bounded to 0 through 10,000,000 guest
instructions and accepted only with `--usb-host-serial-race`. Using the
977,504-byte guarded Image above, SHA-256
`fa3e8eeba36e8183d04fb99206e78d419775bcf6858cbd7f2a2ca615d7087cf2`, three
additional guest runs passed enumeration and all four scripted commands with
zero serial-integrity errors:

| Deferred completion IRQ | Guest instructions at completion | Delayed IRQ events | Result JSON SHA-256 |
|---:|---:|---:|---|
| 64 | 17,769,798 | 19 | `7257c7fd14d5c6b95c21245a9b7a93cf3343ee41e50138a575795545c95568bc` |
| 2,048 | 17,787,493 | 19 | `d215068201270210b7f6dd134a3899362c22e65bb2097872f79a65a6e4302ac8` |
| 65,536 | 18,730,925 | 15 | `2d4e159ffa756411258ab62ff8c41d4a3296e42d15bf2620916e887b09244a4c` |

For example, rerun the 65,536-instruction profile with:

```sh
PYTHONPATH=emulator python3 -m lavemu direct-image \
  build/out/mt6261-emulator/arch/arm/boot/Image \
  --instructions 22000000 --instructions-per-tick 10000 \
  --usb-host-serial-race --usb-ep1-completion-delay 65536 \
  > build/out/lavemu-usb-delay-65536.json
```

These are synthetic scheduling windows, not estimates of controller or host
latency. All three runs use the same virtual FIFO/ACK rules. They expand guest
coverage of the guard but do not identify the physical duplicate's root cause
or substitute for USB-007.

## Scripted virtual USB bus reset

`UsbDeviceControl` has an opt-in `host_reset` profile. Once the guest enables
the documented pull-up and reset interrupt, the profile schedules one virtual
bus reset and raises CIRQ source 25. The controller model exposes the reset
status as a read-and-clear event, following the source's existing status-read
pattern. This profile has no setup packets or host endpoint transactions.

Command:

```sh
PYTHONPATH=emulator python3 -m lavemu direct-image \
  build/out/mt6261-emulator/arch/arm/boot/Image \
  --instructions 18000000 --usb-host-reset
```

The 18M run completed its budget in 191.42 host seconds with no emulator
fault. The controller event log recorded one virtual reset at guest instruction
17,237,456. Linux's UDC interrupt handler wrote trace stage 68 (`BUS_RESET`).
The run counted 1,762 injected IRQ entries and 1,764 virtual GPT events. These
are deterministic model results, not USB waveform/timing or physical
measurements. Later sections record the currently implemented EP0 and bounded
EP1 serial tests; generalized USB behavior remains future work.

## Actual SYSRAM stage and package

The direct-image probes above bypass the RAM stage. The `stage-boot` probe now
loads the real `handoff/stage.bin` at `0x70008800` and the real staged package
at `0x00200000`, then executes the guest stage through its own CRC checks,
copy, ATAG setup, and branch to `0x00008000`. The loader's reviewed
`setup_args()` values seed CACHE_CON=`0x010c` and EMI_REMAP=`3`; these are
pre-jump loader writes, not chip reset values. No BootROM protocol is emulated.

For efficiency, the stage runs without Python instruction callbacks. MMIO
callbacks, memory boundaries, read-only NOR permissions and a strict
instruction budget remain active. At the raw Image entry, tracing is restored
before Linux executes.

Command:

```sh
PYTHONPATH=emulator python3 -m lavemu stage-boot \
  build/out/mt6261-emulator --stage-budget 200000000 \
  --kernel-instructions 2000000
```

Observed emulator result: stage status `9` (`final Linux handoff`), relocated
Image bytes match the built Image immediately before kernel execution, and
the actual Linux guest writes trace checkpoint `7` within a 2,000,000
instruction traced continuation. The stage took 1.161 host seconds; the
traced kernel slice took 21.246 host seconds. Image size/hash: 977,504 bytes,
`63a6aae9906535d7bfe681a224c4f4721535907193cdc13ceaf3e5814bf69d81`;
package: 977,520 bytes,
`e825e2251174db2a3c4751c19a6d0719b63ae8b40ad447d9098016a20948f5a5`;
stage: 556 bytes,
`2efb47bbc62f2abb96b8b22c9c7908c0f77d4d947cd2cfafd5911c1394abe9f3`.
This is LavEmu validation under its ARM926 candidate, not ARM7EJ-S fidelity
or physical-device evidence.

The artifact-dependent `--selftest` suite passed six profiles: the valid
handoff (status 9 and exact pre-entry copy) and guest rejection statuses
`0x101` bad remap, `0x102` active cache, `0x103` bad header, `0x104` bad
source CRC, and `0x105` bad destination CRC. The destination-fault profile
uses a narrow guest memory-write hook: after the real stage reports copy
completion, it flips one byte in the relocated image before the unchanged
destination CRC pass. The guest reaches status `0x105` and does not branch to
the kernel. This is deterministic emulator fault injection, not a hardware
corruption result, and does not cover all exception or cache/remap side
effects.

Run the artifact-dependent loader acceptance checks with:

```sh
PYTHONPATH=emulator python3 -m lavemu stage-boot build/out/mt6261-emulator --selftest
```

## Keypad guest-path test

`configs/mt6261_emulator_keypad_defconfig` is an isolated image configuration
that enables the Linux MT6261 polled keypad and gadget serial, disables the
long physical LED pulse loops, selects the legacy-header 16-bit UPLL access
candidate, and packages the repository's real serial bFLT `/init`. It does not
change the physical bring-up config.

The initial run used the actual guest Image and a scripted virtual host. The
expanded run completed five EP0 requests, then sent `help`, three `txprobe`
commands, and `keys` over EP1 OUT. The guest returned all expected text,
including three exact 112-byte A/B payloads. The virtual matrix exercised all
20 mapped matrix coordinates, in order, with a press and release for each.
Linux `/dev/input/event0` output matched every `EV_KEY` code/value and the
associated `SYN_REPORT` event, then returned to the prompt. The host rejected
missing or reordered records. The guest completed at 33,082,236 instructions
within a 34,000,000 instruction budget (367.75 host seconds). The earlier
single-key run stopped at 28,332,261 instructions. Counts, timing and
transitions are emulator evidence only, not physical keypad validation.

Two setup issues were resolved before this pass: the hardware-oriented keypad
config's default pulse loops consume large instruction budgets, and a
hand-written emulator config omitted the initramfs (the guest entered
`panic()` after stage 12). The tracked emulator config now uses the top-level
`make build` serial initramfs workflow. The panic was identified from sampled
`LR=0x000bef7c`, inside `panic()`; no kernel or physical hardware behavior was
changed to bypass it.

Build/audit evidence for this isolated image:

- Image: 1,002,912 bytes, SHA-256
  `8abac56282cf4aef2a01cc8a75bbe4b57a8f29e5f53d7bd8f810c719c9276ba8`.
- ELF text/data/BSS: 924,548 / 73,892 / 48,376 bytes; linked RAM span
  1,051,288 bytes.
- Stage: 556 bytes, SHA-256
  `2efb47bbc62f2abb96b8b22c9c7908c0f77d4d947cd2cfafd5911c1394abe9f3`.
- Staged package: 1,002,928 bytes, SHA-256
  `a5256dce6f0c7ae17b5ec8eb2614c939f356b51a6d58036e4634fcb53c1504b7`.
- ARM/layout audit passed. Host unit suite: 34 tests passed, including the
  synthetic active-low matrix, timed transitions, and restricted GPIO/KPD
  accesses.
- Raw successful run JSON: `build/out/mt6261-emulator-keypad/keypad-guest-complete.json`,
  SHA-256 `8fb375d6b909f61e16856b8c26035487adcd937f289562cb5c1ac1a89a71769e`.
- The USB transcript oracle was tightened to require the exact command echo,
  response bytes, and prompt adjacency, allowing only the guest's known CRLF
  after `help`. A negative unit test injects a duplicate 112-byte probe and
  requires rejection. The 35-test host suite passes. Re-running the actual
  guest with `--usb-host-keypad` completed at 28,332,261 instructions with
  exit status 0 under the stricter oracle. This validates the emulator's
  scripted transcript and injected-duplicate detection; it does not resolve
  the physical EP1 duplication defect or test queued/concurrent transfers.
- `lavemu regression --profile keypad` now runs this actual guest path after
  the host suite and emits a bounded JSON summary. The full-matrix run passed
  after 75 host unit/component tests, at 33,082,236 instructions. Result file
  `build/out/mt6261-emulator-keypad/keypad-matrix-regression.json` SHA-256:
  `9f1cc318139929352095a8af5cc3dc71129b3e1c91ff5090742ff854ac1b6557`.
  Host elapsed time was 367.75 seconds; the run reports
  `hardware_verified: false`.
  The basic 100k guest-entry run and all five SYSRAM stage acceptance/rejection
  cases also passed through the runner. JSON files remain under ignored
  `build/out/`; they are reproducible artifacts, not committed build output.
- The actual SYSRAM stage also passed its five-profile acceptance suite for
  this package; a 1M traced kernel continuation verified status `9`, exact
  Image copy and the `start_kernel()` checkpoint. Stage JSON SHA-256:
  `3b89cf002ac08f85a6462a507005fdafeb4434d75ccdeab104e4b09a765978dc`.

This is a scripted emulator result, not physical keypad validation. Input
electrical behavior, physical key mapping, debounce under real contact bounce,
and actual ARM7EJ-S/MT6261 execution remain unverified.

## Keypad LED class guest path

`configs/mt6261_emulator_led_defconfig` enables the actual MT6261 keypad LED
class driver, SYSFS, and the repository's bFLT serial init. The parallel
`configs/mt6261_usb_serial_led_defconfig` is the physical-test candidate. The
initramfs manifest creates `/sys`; an earlier guest run showed that mounting
SYSFS fails when the mountpoint is absent, and the command loop then reports
the LED interface unavailable. The initramfs builder has a host regression for
the `/dev`, `/proc`, and `/sys` mount directories.

The scripted LED host sends `help`, `ledon`, and `ledoff` through the actual
Linux gadget serial path in the emulator-specific image. LavEmu selects
virtual PMU reset value 0 explicitly for this profile (not a claim about
silicon reset state), and the LED oracle
requires the guest driver's final writes to `PMU_KPLED_CON0` to be 3 then 0.
The emulator image is 1,003,072 bytes, SHA-256
`9625d05e4a219523d856e02a0fbd7fab838b80c7bd117dc81b1c594236522767`.
The separately built physical-test image is 985,856 bytes, SHA-256
`c1e2c1758d7119defe5239d7f43aa504c4b8e17fccb377cd0ae6bad0037b3afe`; its
staging package is 985,872 bytes, SHA-256
`ec091e3338fb03c3d97ba9fbb096bb42e2ba93c34ac53f0fdb9754e47ac247b0`.
This is target guest execution against a synthetic MMIO model, not a physical
LED result. LED-001 remains queued for hardware.

The regression completed all three serial commands at 18,097,596 guest
instructions in 196.77 host seconds, with enumeration complete, three
responses checked, no transcript errors, and final LED writes 3 then 0. Raw
result JSON is kept under ignored build output as
`build/out/mt6261-emulator-led/keypad-led-regression.json`, SHA-256
`7527a2a87649925a58ce1dfd4b289054ce39b38deec4465e24b84bf4998d286a`.

## Read-only RTC guest path

`configs/mt6261_emulator_rtc_defconfig` enables the source-derived, read-only
RTC class driver and proc interface in the actual guest. The fixed fixture
answers only 16-bit reads at the seven source-derived offsets and fails closed
for writes or unknown offsets. Its values correspond to the synthetic
calendar 2024-02-29 12:34:56. The scripted host issues two `rtc` commands and
requires the exact `/proc/driver/rtc` output plus repeated ordered field reads.

The guest enumerated, returned the help response and both RTC responses, and
completed with no USB transcript errors at 18,155,288 guest instructions
(200.27 host seconds). LavEmu captured 24 reads: three complete eight-read
calendar samples. Image size is 1,011,328 bytes, SHA-256
`2554dca7f612ba8bf0c2b24bc33a3f6daa73b435655f14e71e5db5166d95ce81`;
staged package size is 1,011,344 bytes, SHA-256
`636fd3003636d7f782ba9fefb331bccb5e3812200b4a16c6518cfa5dd3a65b0e`.
Result JSON is
`build/out/mt6261-emulator-rtc/rtc-regression.json`, SHA-256
`912b776407e0742772f76d36544a2eaf45fa60da5ade91ca9f94b9d0b565cf33`.
This is emulator software-path evidence only; silicon register correctness,
calendar progression and RTC power state remain physical hardware questions.

## Optional initcall trace and matched no-PTY memory profiles

The SLOB profile previously stopped before USB. To identify its last kernel
init boundary, patch 0025 adds an opt-in four-word checkpoint at `0x3100` in
reserved low RAM. LavEmu decodes it only when the record magic matches. In an
instrumented SLOB run with the regular PTY configuration, sequence 73
identified `pty_init` as entered and not returned at 24,000,000 instructions.
The last periodic PC sample was in `slob_page_alloc`; there was no exception,
but this does not establish an allocator deadlock.

The serial diagnostic process is a direct gadget-TTY command loop, so two
separate emulator configs disabled both UNIX98 and legacy PTYs. They differed
only in SLAB versus SLOB selection. The actual target Image executed in
LavEmu with synthetic USB/MMIO and completed four commands in each case:

| Profile | Guest instructions | MemFree | MemAvailable | Serial errors |
|---|---:|---:|---:|---:|
| SLAB, no PTY | 3,110,304 | 2,432 KiB | 2,176 KiB | 0 |
| SLOB, no PTY | 4,718,138 | 2,560 KiB | 2,292 KiB | 0 |

The SLOB image was 1,002,656 bytes (`c326532e…cd94ea`); the SLAB image was
1,010,976 bytes (`c35f5ba1…a54053`). Both reached trace stage 13 and returned
four commands with increasing guest uptime. The PTY-disabled configs are
emulator-only diagnostic profiles; this result does not establish physical
SLOB performance, explain the precise PTY/SLOB interaction, or validate the
normal interactive shell configuration. Full hashes, memory fields, image
audit and result JSON hashes are in `docs/MEMORY_PROFILE.md`.
