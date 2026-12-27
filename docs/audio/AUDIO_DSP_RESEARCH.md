# MT6261 audio DSP INIT failure: pinned legacy evidence

**Scope / provenance.** Read-only audit of `/home/armevox/linux-mt6261/references/re-mt6261` at `630d5e3652751ba615e855f7d25c2177e86890c7`. Read `/home/armevox/linux-mt6261-audio/docs/HANDOFF.md` and `AGENTS.md` first. The note records what the checkout documents; P14 entries are historical operator reports, not independently reproduced logs. I did not connect to hardware or retrieve/copy any binary, dump, private data, or proprietary blob.

## What fails

- **SOURCE_SUPPORTED:** The stuck field is DSP PCM control at `0x82207E0C` (`DSP_PCM_CTRL`), whose states are IDLE=0, INIT=1, READY=2, START=4, RUNNING=8, ABORT=0x40 (`firmware/hal/audio_pcm.h:19-24`; SDK summary `docs/reports/SDK_SOURCES.md:34-53`). The stock AP start sequence writes INIT, waits for DSP RUNNING, services READY by consuming/clearing W/R pointers and writing START; stock stop requests IDLE and may force ABORT (`docs/HW_PROBES.md:446-454`; implementation `firmware/hal/audio_pcm.c:775-812`).
- **HARDWARE_PENDING (reported):** P14 says ROM boot handshake succeeds (`auddsp b`: `rc=0 boot=1 d74=5555/6666`), but PCM control does not advance, no ring geometry is published, cursor stays zero, and a 440 Hz/2 s probe is inaudible (`docs/HW_PROBES.md:198-221`). These are report strings in a research note; no raw USB transcript/log is present in this checkout (`find` found no audio/DSP log file).
- **HARDWARE_PENDING (reported):** Latest summarized playback result after adding the omitted start call: `audsine 440 500` -> `sent=8000 start=1 geom=0 b14=8000`; DSP stays INIT (`docs/HW_PROBES.md:338-349`). `start=1` is the last state returned after timeout, not success. The code now makes that 50 ms bounded request (`firmware/hal/audio_pcm.c:775-797, 522-546`).
- **SOURCE_SUPPORTED:** Sine samples are written to the default/configured DPRAM ring; no proof of consumption or analog PCM output follows from `sent` (`firmware/hal/audio_pcm.c:573-591, 832+`). The separate PMU amp-toggle beep reportedly works, but is not the PCM path (`docs/reports/AUDIO_RESEARCH.md` §1; `README.md:97,122`).

## History, attempts, and dependencies

1. **Initial gate / AP init.** Older “phase-1 timeout” no longer reproduced: boot handshake then passed, with fresh `0x8888` ack (`HW_PROBES.md:198-202,220-221`). The stock Island loader was transcribed and selector 5 payload set loaded (bank 4, bank 6, bank 3); INIT/geometry still failed (`222-246`). Stock interface-init DM blocks and writes were transcribed/replayed; mailbox did not wake (`247-251`).
2. **Module and geometry sweeps.** Selector modes 1–15 had identical empty mailbox (`211-213`). Selectors 5, 7, 25, 24/AudioHeader and 0x1771 were tried; none started the PCM task (`240-246, 287-337, 455-471`). Preloading off/len/bank made `geom=1` only by software observation; DSP did not consume samples and command bits remained unacknowledged (`308-320,465-471`). These are documented experiment reports, not source-level proof of all selector prerequisites.
3. **Missing AP start fixed.** Investigation found playback configured route/registers and polled geometry without invoking existing `audio_pcm_dsp_start`; call added after playback setup (`338-349`, implementation `audio_pcm.c:522-546`). Hardware still returned INIT, isolating the remaining observable failure to no DSP response after INIT.
4. **Mailboxes and execution ambiguity.** DSP-published `0x82207C50..56` values were stable; AP writes to command nibbles did not change/ack them and geometry remained zero (`HW_PROBES.md:411-419`). But checksum comparisons across supposedly identical boots differed, and `dspprobe` control/test diffs matched; report explicitly calls loaded-island execution test inconclusive (`472-486`). DSP PM reads as zero/uninspectable, while DM is readable (`208-210, 512-514`).
5. **More gates checked.** DSP interface init replay includes mailbox/config words and `0x82CA000C |= 0x70` yet no wake (`247-251`). SDK says `DDID_AudioHeader` open prefix is clear common flag then download module, then `pcmsink_Audio_Dsp_Init`, then `AM_AudioPlaybackOn`; only the first two operations are explicitly evidenced in the local playback path (`SDK_SOURCES.md:43-50,62-70`; P14 `330-337`). Enabling TDMA clock/frame made counter advance but INIT/geometry remained stuck (`HW_PROBES.md:515-525`).

**Dependencies stated by evidence:** selector firmware downloads / Island-A loader, DSP ROM handshake, DSP audio DM init tables, `DSP_AUDIO_FLEXI_CTRL` (`0x82207CC8 |= 5`), route/AFE and rate setup, ring geometry, and the AP↔DSP PCM state protocol. The SDK path additionally names `pcmsink_Audio_Dsp_Init`, playback-on setup, and interrupt-driven D2C `DP_D2C_PCM_P` refill (`SDK_SOURCES.md:43-53`). This last interrupt dependency matters: a polled AP start implementation matching the state values does not establish that the stock service has been fully reproduced.

## Contradictions and confidence

- **SOURCE_SUPPORTED / correction:** The older `AUDIO_RESEARCH.md` says “Phase-0 HW experiment still pending” and cautions that stable speaker-route values were still to be captured (§5.3, §7). Later P14 records route/start work and HW outcomes, so P14 supersedes that status, but not its warning that analog route correctness and stock runtime behavior require evidence. Top-level README says AFE digital/DAC registers and DM tables were transcribed, yet P14 says DSP never leaves INIT (`README.md:97,122`; `HW_PROBES.md:540-550`).
- **CONTRADICTION / unresolved:** P14 §1 concludes DSP does not run PCM-processing firmware because it never publishes geometry (`198-219`); later §8 says mailbox publication proves DSP main loop runs but PCM service is not started (`411-419`); then §11 attributes no transition to DSP-internal gate **or** AP-raised IPC interrupt (`455-471`). Treat “DSP-side startup/response is the remaining blocker” as symptom localization only, not a proven root cause.
- **UNKNOWN:** `SDK_SOURCES.md:28-30` and README call the core ADSP-21xx-compatible based on disassembly/precedent. P14 says PM is inaccessible and ISA deduction remains inference (`487-514`). Do not treat family compatibility as verified silicon documentation.
- **UNKNOWN:** “AP side stock-complete” in P14 (`465-471`) coexists with SDK's interrupt-driven D2C refill contract (`SDK_SOURCES.md:51-53`) and `pcmsink_Audio_Dsp_Init` dependency (`43-50`). Exact equivalence to stock service/open path is not demonstrated in cited material.
- **HARDWARE_PENDING:** P14 has command/result snippets but no timestamped raw transcript, board serial/identity, build hash for each test, or reproducible capture artifact. P25 identifies diagnostic build `f49ee54`; later update identifies image FNV `5332A97C` only for the start-call test (`321-349`).

## Transport prospects and safe next evidence

- **SOURCE_SUPPORTED:** Legacy docs describe CDC/bulk debug as working and `lava_dbg.py` direct bulk support (`HANDOFF.md` peripheral inventory; pinned `README.md:62`). Probe commands print structured results over `usb_printf` (`firmware/main.c:2870-2893,3021-3031,3215-3239`). This is a plausible read-only evidence channel; not independently verified in this task.
- **HARDWARE_PENDING** Review existing logs first. Any future RAM-only capture must exclude legacy route, speaker and test-tone commands. See AUDIO_PENDING_TESTS.md.
- **HYPOTHESIS:** First discriminate missing `pcmsink_Audio_Dsp_Init`/boot-time mailbox setup and D2C interrupt routing from DSP image execution/loader prerequisites. Keep one change per reversible RAM experiment and compare raw snapshots. Do not widen to undocumented register pokes: `AUDIO_RESEARCH.md` explicitly warns against invented AFE writes (§5.3), and this task forbids device interaction.

## Commands and results (this audit)

- `git -C .../references/re-mt6261 rev-parse HEAD` -> `630d5e3652751ba615e855f7d25c2177e86890c7`; `status --short --branch` -> `## HEAD (no branch)`.
- `rg -n -i "dsp|audio|pcm|init|beep|codec" ...` -> located P14, README/CHANGELOG/ROADMAP and implementation references; output truncated, followed by targeted `nl -ba` reads.
- `nl -ba docs/HW_PROBES.md` ranges 196–355, 411–555; `nl -ba docs/reports/SDK_SOURCES.md` 1–100; `nl -ba firmware/hal/audio_pcm.c` 100–210, 360–610, 760–812; `nl -ba firmware/main.c` 2870–2910, 3021–3055, 3215–3245 -> source and report lines cited above.
- `find . -type f (audio/DSP/log patterns)` -> no raw audio/DSP log file; only research docs, source and DSP tooling found.
- No tests/build/hardware commands run; no reference or main-repository files modified. Only this `/tmp` note is created.

## Open questions

1. Is `pcmsink_Audio_Dsp_Init` (and its exact ordering/side effects) actually implemented, beyond AudioHeader download and static DM tables?
2. Is D2C PCM interrupt configured/acknowledged and delivered, and can DSP transition INIT without that ISR path?
3. Which required DSP image/module/ROM state is truly executing? Current PRAM visibility is insufficient and checksum evidence is explicitly inconclusive.
4. Does current source correspond to the reported hardware image and board? Need raw per-build captures.
5. What is the authoritative AFE speaker-route active snapshot? Earlier research leaves stable route capture open.

**Escalation:** no hard blocker to this documentation task. The unresolved init decision is whether to pursue AP-side `pcmsink_Audio_Dsp_Init`/interrupt setup or DSP image execution first; current records cannot distinguish them. No hardware interaction or code changes were attempted.

## Review decision and dependency graph

SOURCE_SUPPORTED from the pinned implementation, not a required silicon order.
See audio_pcm.c:181–326,410–458,496–553,703–812 and the P14 citations above.

    ARM init -> gate/reset writes -> ROM exchanges -> conditional module loads
        -> DM/DPRAM setup -> AFE setup and playback parameters -> INIT
        -> [READY -> AP pointer service -> START] -> RUNNING
        -> require DSP-owned geometry + cursor progress + refill service
        -> independently require verified route and acoustic evidence

UNKNOWN edges include actual PM execution, cache visibility, the stock task
scheduler/interrupt setup and whether READY service is required before RUNNING.
The legacy loop accepts RUNNING directly. At lines 432 and 454 the ARM writes
0x8000 to 0x82207B14 on both enable and disable. Its persistence cannot
identify PCM_CTRL. Lines 480–553 allow fallback geometry and mark active even
after failed start. Lines 525–529 select a frame count, not proof of a DSP
ring. A Linux backend must fail closed on all three ambiguities.

The legacy cold path attempts its own startup. A previous stock session is
not an explicit prerequisite in audio_pcm_init. Residual state is UNKNOWN.
Do not infer cold equivalence from a single ROM acknowledgment.

## Continuation verdict from af7ac7e

**SOURCE_SUPPORTED.** [The reconstructed stock graph](DSP_INITIALIZATION.md)
now separates an initialization problem from a callback problem. The
legacy control sequence borrows the common flag and playback helper
from the zero-mode branch but requests INIT as in the nonzero-mode
branch. The latter uses selector 24 at open, unlike cold mode 0.
Both select C03 and C02. Their request words differ. The legacy
mask also makes its explicit mode-24 experiment differ from stock.

**HOST_VALIDATED / EMULATOR_VALIDATED.** Supplying event 5 with an
unchanged 1 never published geometry in the tested service. Supplying
2 explicitly caused the AP to save W/R and sum, clear W/R and write
4. A lost callback explains a possible failure after 2. The replay
does not show that interrupt loss alone causes the original stable 1.
Selector 6001 lacks C12 in the legacy port. The decoded 6001 callers
are different from the selector-24 call at this PCM open site.

**BLOCKED.** Three approaches constrain the failure without proving a
root cause. Array and descriptor comparison establishes the content
available to the legacy loader. Stock branch and ISR reconstruction
establishes the ARM-side order. Bounded instruction replay establishes
the reaction to supplied inputs. None establishes physical reset state,
execution of the downloaded DSP program, a live event source or the
DSP-side condition that publishes READY. No matching PSRAM snapshot,
cold audio trace or PCM log was found in the inspected local inventory.
No repeat of the physical selector sweep is proposed.
