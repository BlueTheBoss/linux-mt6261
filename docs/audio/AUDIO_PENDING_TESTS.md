# Physical review proposal and open evidence

HARDWARE_PENDING. No physical candidate is ready. The synthetic image
replaces PID 1 and belongs only in LavEmu. Do not boot it on the phone.

1. **Stock equivalence.** The [AP reconstruction](DSP_INITIALIZATION.md)
   resolves translated code, service branches and callback binding.
   Obtain existing evidence of the selected option byte and ARM service
   flags. Identify the writer of F008CF54 and its entry for logical 26.
   Literal references, controller helper analysis and legacy IRQ names
   have not established the runtime value. Verify the peripheral-level
   clear/rearm contract independently. Do not interpret the legacy source
   31 label as the stock mapping.
2. **Dispatch.** Obtain an existing timestamped cold-start capture with image
   identity, ARM-to-DSP events, state changes, cursor and ownership. Prove
   whether any module executes after the ROM handshake. Compare the actual
   stock refill event with polling. Skip broad selector sweeps, TDMA replays,
   route pokes and default rings. IRQ 31 naming alone gives no acknowledgement
   semantics. No live reads until read side effects and ownership are reviewed.
3. **Review gate.** Submit exact source diff, per-access citations, memory
   reservation diagram, timeouts, logging, rollback and a RAM-only candidate
   hash to owner and current hardware operator. Wait for explicit handoff and
   approval. Use the established RAM flow and discover current LavFlash entries
   then. No menu index or unreviewed launch command is provided.
4. **First coordinated test.** Only after review, record boot identity and
   one bounded digital trace with physical output disabled. Require a new
   DSP-authored transition, geometry and consumer progress. Stop immediately
   on timeout, reset, unexpected data, lost USB or any peripheral regression.
   Preserve raw logs privately, sanitize shared findings and release the device.
5. **Later playback.** Require separate approval for a short synthetic fixture
   through a proven route at the lowest established device volume. Verify stop,
   silence, cleanup and repeatability without headphones. Do not vary unknown
   analog settings. Check coexistence with USB, framebuffer, keypad, LEDs, MMC
   reads and the normal native shell. Measure memory, CPU, IRQs, latency and
   underruns at idle and under load.
6. **Later capture.** Explicit user start only after separate authorization
   and ADC route, rate, buffer lifetime, overrun and stop semantics are known.
   Short, single, bounded RAM-only recording with an immediate stop and
   verified shutdown. No background recording, retained audio or bias changes.

No flash, storage writes, voltage changes, bootloader edits, device discovery,
USB claiming or changes to another operator's session are part of this plan.
