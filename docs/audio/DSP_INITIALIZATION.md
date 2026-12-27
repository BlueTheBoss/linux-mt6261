# MT6261 PCM initialization and event dispatch

**Finding.** The legacy implementation combines parts of two different
stock open paths. The branch that writes PCM INIT calls the selector-24
loader and installs a callback for event 5. The callback consumes an
already published READY. In an isolated replay it leaves INIT unchanged.
The producer of READY and its exact enabling conditions remain **UNKNOWN**.

## Evidence and confidence

All hexadecimal locations below are ARM virtual addresses in the
[hash-pinned replay](dsp-replay.json) unless marked as file offsets.
Odd function pointers select Thumb. XIP offsets subtract 10000000, translated
ALICE offsets subtract 1024C800 and secondary offsets subtract F02684CC.
**SOURCE_SUPPORTED** means high confidence in a decoded instruction, data
reference or cited source. **HOST_VALIDATED** and **EMULATOR_VALIDATED**
apply only to the indicated software fragments. Interpretations of service
intent have lower confidence. Physical execution is **HARDWARE_PENDING**.

## Dependency graph

Rows are dependencies, not a single total order. The RTOS tasks and interrupt
setup are separate branches. No observed boot transcript orders them relative
to each other. The stock addresses identify the evidence for each edge.

| Stage and source | Inputs → observed software action | Failure boundary and uncertainty |
|---|---|---|
| A. ARM task descriptors, 10064430 and table below | Factories return task records. AUDIO entry calls 10013834, which obtains an event object and HISR handle and clears slot IDs and pending state | No proof of scheduling, queue traffic or Linux equivalents. A late reset of the slots could erase registration |
| A. L1Audio, 10013888–A2 → 100378C0/C8, 10037A58, 100378D0 | Calls into F026B8D8, F026B9D0, F0305B12, F026BACC. F026B8EC–F4 clears ARM state, F026B90A–99C touches shared configuration and 82CA000C | Missing runtime initial contents, reset release, clock and shared-memory ownership. See pinned audio_pcm.c:181–326 for a distinct legacy path |
| B. Mode selection, F0303B88–BA8 and F0303BF0–3C56 | First caller can clear F00AC794. Second copies options byte +3 there. Both have calls to F030382A | Selected live caller, option values and preceding MED message remain UNKNOWN |
| C. Callback installation, F0303838–3E → F02EA318 → 1005B6FC | ID 5, F03037B1, argument 0 → first free slot of five | Full table calls 10043F64 at 1005B72E. No checked success value here. Missing slot prevents this callback |
| B. Preparation, F0303890 → F02D133C, F03038AA–BA | Clear common halfword, conditionally run extra setup, OR 5 into 82207CC8, request selector 24 through F02EAFB8 → 1005B8A0 | Other setup depends on F0305644. Request alone proves no execution |
| B. Loader, 1005B8A0–B9F2 | Prior busy handling, pre-helper, two replies enclosing C03 then C02. See loader details below | Counter expiry calls error path. No verified DSP PC, executable identity or cold-start state |
| D. Nonzero mode, F03038BE–CC | Set byte F00AC7B6 to 2. Call F02AE2AC before writing INIT | Separate ARM state. Loader return overwritten. Mode zero takes a different branch |
| D. Service, F02AE2AC–E0 | F030647A(5,0), F0307C80(F02B6B7D,0,0), conditional F0305FE4(5), F0307D00, F030144C, F0306A28 | Shared service initialization depends on prior activity. Unequal counters can delay indefinitely. No validated Linux timeout budget |
| E. IRQ setup, F027015C–170 | Logical 26 → mapped source → L1D_DSP2CPU handler F027D4A1, unmask | Table at F008CF54 unavailable at runtime. No proven physical line or clear protocol |
| E. IRQ input, F027D4AE–534 | 82CA0010 flags and three data lanes → F02E8898 → 1001A148 | Mask mismatch or filtered value suppresses this edge. Which lane carries 5 on this board is UNKNOWN |
| E. Dispatch, 1001A178–1E0 → 1001B5E4 | Raw ID 5 → matching slot pending, schedule via 10041E04. HISR 10013774 clears bit then calls slot function | A miss omits the slot callback. A separate raw-ID tail can still schedule HISR. Scheduling and interrupt delivery were not replayed |
| F. INIT, F03038CE–DC | Write 1 to 82207E0C, loop until 8 with delay argument 2 | No local deadline in stock. The producer of 2 and geometry is BLOCKED. Delay units unverified |
| G. READY service, F03037B0–C0 → F030362A–60 | Nonzero mode and CTRL 2 → snapshot two halfwords and sum, clear both, write START 4 | CTRL 1 skips START. No independently observed transition from 4 to 8, refill or consumer advance |

## A. Task identity and control flow

The primary task table uses 24-byte records. Index is zero-based, distinct
from module identifiers, interrupt numbers and slot IDs. The ALICE factories
store a pointer through their argument and return 1. Treating the loaded
literal as an executable function loses the next indirection.

| Queue and index | Record | Factory | Descriptor | Main, init pointers |
|---|---|---|---|---|
| AUDIO 43 | 10064838 | 1024D76D | F036C218 | 1024EB1F, 1024EB11 |
| L1AUDIO_SPH_SRV 44 | 10064850 | 1024D761 | F036C300 | 1024EB39, zero |
| MED 97 | 10064D48 | 1024D785 | F036DA58 | 1024EC4D, F0177A39 |

AUDIO at 1024EB1E calls 10043518 and 1003CC34 with r1=5C,
then calls 10013834 at 1024EB2E. At 10013838–48 the event handle and
10037204(8) result enter B+8 and B+1C, B=F00613E4. The 10013920–42
loop waits through 100428F4 and scans 18 event positions, invoking
the pointer at B+20+4i with the argument at B+68+4i (offsets hex).
The five callback slots below form a different dispatch mechanism.

The speech and MED loops starting at 1024EB38 and 1024EC4C use 1003F022
and dispatch to 102509E0 and 10250B3C respectively. The precise message
path to the PCM open callers is unresolved. Capture states and buffers in
pinned docs/STOCK_RE.md:1320–1322 do not establish recording ownership.

## B. Selector and return semantics

**SOURCE_SUPPORTED.** The direct selector at F03038B6 is 24. Separate
callers use 25 at F02AE9B2–B4, and 6001 at F02CBD28–2A, F02DAF1A–1C,
F02DF9FC–FE, F030FF06–08 and F033F8C0–C2. ALICE calls at 103C059A and
103C2C7C use 5 and 0. No evidence requires loading all these selectors
for PCM. See [arithmetic](DSP_SELECTORS.md) and [segment keys](DSP_LOAD.md).

* 1005B8A6–AE first calls three veneers. The first reaches the counter wait
  at F0307D00. At 1005B8B6–C6 and B8EA–F6 stock delays up to ten times
  on bit 15 of 82207E78 before clearing it. Legacy clears immediately.
* 10028D88 increments the byte at F00614D9 and writes FFFF to 82207410.
  10028DB4 decrements it. On zero, 10037A80 → F030A3A4 writes 000B there
  only if the halfword at F008C324 is zero. The HISR uses the same pair.
  No assignment of hardware semantics to this field is justified.
* 1005B8CC–DE writes the request then zero to 83030008. Polls at
  1005B904 and 1005B9E0 each expect 8888 at 82207CF4. The first reply
  is cleared before expansion. The post-helper, request clear and write
  of 1 to 83030008 precede the second poll. Each mismatch path starts
  with a counter of 20000 hex. At expiry both call 10043F64, which
  records a caller site and calls 1005C220. Recovery or return from
  this error path is UNKNOWN. The normal tail clears the second reply,
  stores the selector low byte at F009548C and returns zero.
* Pinned firmware/hal/audio_pcm.c:703–759 instead returns -1 on the first
  timeout, -2 on the second, zero on both replies. Lines 323–326 set
  g_dsp_booted first and discard this result. Lines 495–511 can reuse
  that state. The diagnostic requires a recorded zero and complete ordered
  segments. It never converts an unknown return or a cached flag to zero.

## D. Two open paths

For nonzero mode F0307C80 has conditional setup when F008E4B4 is zero,
including F02B6C90, F03069F4 conditionally, and F0306DB8. F0307CC8–F4
uses the third argument. Zero invokes the callback immediately. Nonzero
uses an eight-entry function/argument queue with a masked producer index.
F02B6BAA–B2 ORs 20 hex into the ARM halfword F008E4B4. F02B6BCC calls
F0306F98, which clears bit 0 at 82207CE0 at F0306FE4–EC. The subsequent
write at F02B6BE0 is guarded by a fresh zero test of F008E4B4. It cannot
be assumed unconditional. F0307D00 waits for F008E6E4 and F008E6E8 to
match. The ARM flag and these queue counters are separate from PCM CTRL.

For zero mode F030390C–3E can initialize context fields and clear W/R,
then calls F0303210 and F0305248. The latter ORs 8 into **82207E7A**
at F03052F4–FC and passes **F02B69B9** to F0307C80 at F0305310–14.
The selector-25 caller also calls F0305248 at F02AEA28. The zero-mode
branch omits the local INIT wait, but follows the same selector-24 call
and still uses shared fields. No autonomous DAC FIFO, digital output or
DMA ownership contract follows. **BLOCKED** as an independent PCM route.

The legacy playback helper explicitly cites F02B69B8 and F03052F4
(audio_pcm.c:412–444), then uses the INIT sequence at :775–797.
The mixed sequence is a concrete discrepancy. Whether it prevents READY
is a **HYPOTHESIS**. Changing the request bit alone cannot reproduce the
stock control flow.

## E. Controller, mailbox and callback

**SOURCE_SUPPORTED.** F027015C–170 passes logical 1A hex with argument
zero to F02E9D80 → 10040998 and installs the Thumb handler with
F02E9D88 → 100409E4. The name is at F0270208. For this ID, registration
reads byte F008CF54[1A] and populates the 12-byte record at
F008CFEC + 12 × mapped source (ID, function, name). 10040A28 uses
the same translation for unmask, subject to an early return. F027D4A0
begins with a mask via F02EAE88 → 1003FE40 and ends with unmask at
F027D55A. The primary image block at 100C25FA–2676 gets the active
code via 100C269C, indexes that table, calls +4 and issues EOI via
100C29C4 → 1000C978. These are image analysis addresses. Runtime
relocation of this interrupt block has not been tested.

F027D500–530 tests status bits 4, 5 and 6 respectively for data from
82CA0060, 64 and 68. All three reject zero. Only the first also filters
8888. At 1001A16E the ARM writes halfword 1 to 82CA007C. Neither that
write nor clearing 82207E84 in the callback proves a peripheral ACK.
Controller EOI, these stores and software slot clearing are distinct.

10037930 → F029DA3A → F02A80E4 decodes IDs 1/2 as bit groups.
1001A188–AC scans bits 1..12 and forwards index+6 except index 4.
Other inputs including 5 take 1001A1C8–CA unchanged. With B=F00613E4,
1005B6FC stores IDs at B+CC+2i, callbacks at B+B8+4i and arguments
at B+D8+4i. 1001B5E4 sets bit i at B+EC. For matches the HISR
clears the bit at 1001379E before calling through 100137B4.
1001A1D8–DC separately stores the raw ID at B+C and schedules the HISR.
The replay stops before this tail. Its negative cases exclude only the
matched-slot service. Pinned irq.c:98–149 masks unhandled sources.
The custom dispatcher has no matching DSP handler.

## F and G. Discriminating observations

**HOST_VALIDATED** by stock_replay.py and **EMULATOR_VALIDATED** for the
service fragment by test_dsp_contract.py. With a zeroed private context,
nonzero mode and supplied W/R 16 and 32, event 5 plus INIT leaves both
pointers untouched. Event 5 plus supplied READY saves 32,16,48 at
F00AC788, clears the pointers and writes 4. Wrong ID or absent registration
does not set a slot bit. The callback stops before refill. No test produces
a DSP-authored 2 or 8. Legacy polling also handles an observed 2, but
discards the two pointer values. A lost callback alone would more directly
explain a persistent 2 than persistent 1. A short missed transition, an
indirect dependence on interrupts or failed earlier setup remains possible.
