# USB gadget serial duplication audit

## Observed behavior

Raw host transcripts include repeated device output, and `--trace` captured
identical payload bytes in separate completed EP1 bulk-IN transfers. The
repetition therefore precedes terminal rendering. The prior trace also
showed a clean static `help` response and repeated packet-sized chunks for
`/proc/version`; this is evidence against a simple terminal-only rendering
problem, not a complete layer diagnosis. USB-004 captured one 112-byte
`txprobe` write (64 `A` bytes then 48 `B` bytes) as three 64-byte `A` IN
completions followed by one 48-byte `B` completion. The separate static
`help` response in that session was received once. This confirms duplication
in the device-to-host stream for this multi-packet response, but does not yet
identify its source.

## Source path reviewed

The pinned Linux 3.18.140 sources are in `build/prepared/linux-3.18.140`
and are reconstructed from the tracked upstream revision and patch series.
The relevant paths are:

1. bFLT `/init` calls `write()` on the gadget TTY.
2. `drivers/usb/gadget/function/u_serial.c:gs_write()` copies those bytes
   into its bounded circular write buffer.
3. `gs_start_tx()` removes at most one endpoint max-packet chunk from that
   buffer, removes one request from `write_pool`, and queues it once.
4. `gs_write_complete()` returns the completed request to `write_pool`,
   decrements `write_started`, and calls `gs_start_tx()` to submit the next
   chunk.
5. The MT6261 UDC's `ep1_kick_in()` copies the first queued request's
   uncompleted slice into the EP1 FIFO. `ep1_in_done()` advances request
   `actual` by that sent packet only when EP1 `TXPKTRDY` is clear, completes
   a finished request, and kicks the next packet.

This audit found no statically demonstrated second call to submit an already
consumed g_serial buffer range. The completion callback can queue the next
request while the UDC is inside its request giveback path, so that reentrant
queue behavior still needs hardware-correlated tracing. The source alone
does not establish the controller's exact transmit completion and shared
EP1 mode-switch timing.

## Interrupt and FIFO acknowledgement

The UDC reads global IN, OUT, and USB status registers at controller offsets
`+0x02`, `+0x04`, and `+0x06`. The pinned legacy USB service also reads these
status registers. EP1 OUT data is drained from the byte FIFO and CSR1 is
written to zero afterward. EP1 IN completion is inferred from the endpoint
CSR's `TXPKTRDY` bit clearing. Neither code path contains a source comment or
documented status-register write-one-to-clear contract. A speculative
acknowledgement write is therefore not justified by the available evidence.

The EP1 direction bit is switched around PIO access because IN and OUT share
the indexed endpoint registers. The known bulk test confirms individual
alternating transfers but does not establish concurrent queue timing or
prove that the direction switch cannot expose stale status/FIFO state.

## Result and next evidence

The captured host payloads rule out terminal-only rendering and demonstrate
that the 64-byte segment is repeated in the USB IN stream at queue depth 16.
The q1 diagnostic (`CONFIG_USB_G_SERIAL_SINGLE_REQUEST=y`) produced four
single 64-byte-A/48-byte-B responses in one Linux session, followed by a
successful host-bridge close/reopen and three more exact responses. Uptime
advanced across the bridge reconnect. This implicates the multi-request
queueing path but does not identify whether the defect is in g_serial request
chaining or EP1 FIFO/request accounting, nor does it establish arbitrary
payload or long-run integrity. The planned usbmon capture was unavailable
because the host kernel lacks the usbmon module. Preserve q1 as an isolated
diagnostic; do not change the stable queue depth until the root cause or a
broader correction is verified. Do not change interrupt acknowledgement
without documented status semantics.
