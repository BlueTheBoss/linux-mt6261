# Known hardware issues and open questions

Evidence IDs and variant attribution are in [the ledger](HARDWARE_EVIDENCE.md).
The legacy report index and changelog are preserved through the gitlink
(`docs/reports/INDEX.md:7–44`, `CHANGELOG.md`).

| Issue | Legacy result | Linux gate |
|---|---|---|
| SYSRAM size | 52 KB label contradicts the 44 KiB range. Bootable link window is 10 KiB (MEM-1). | Use only the documented window for planning. Measure retained space separately. |
| PSRAM state | Legacy remaps an existing memory bank and reports sparse word probes after an initial wrong-view failure. Initialization from BROM-only state, aliasing, bank end and warm-reset retention are unresolved (MEM-2/4). | Check volatile PSRAM from a bounded stage before declaring memory to Linux. |
| Watchdog and power | RAM and cold battery paths differ. Wrong access width or missed power hold can reset the board (BOOT-1/2). | Record entry power and watchdog state, and distinguish reset from an exception. |
| IRQ storm and SWI loop | Legacy masks an unhandled level and corrected an SWI return that repeated the instruction (CPU-3, IRQ-1). | Confirm peripheral ACK before controller EOI, and validate IRQ, SWI and abort returns independently. |
| Timer ambiguity | GPT4 is used as a clock source. GPT1 repeat rate is approximate. Reads of GPT status consume pending bits (TIME-1/2). | Measure frequency and wrap. Give the timer driver exclusive ownership of status reads. |
| Cache and DMA | Legacy disables AHB cache at entry, then optionally caches selected XIP or CPU-only ranges. Static MPU attributes are incomplete (CACHE-1/2, MPU-1). | Establish an uncached handoff and demonstrate instruction visibility before enabling cache or DMA. |
| USB stalls | Legacy reports dropped bytes under bursts, reset recovery and exact-64-byte/ZLP bugs. Earlier cold boot was silent (DIAG-1, legacy README.md:90–91 and lava_dbg.py:2–20). | First-stage transport needs bounded progress, retransmission and clear detach behavior. |
| No confirmed UART | MMIO declarations and 16550-like description do not establish physical output (DIAG-2). | Keep a bounded RAM trace as the first diagnostic. |
| Other devices | LCD clock and pinmux failures are recorded in legacy docs/HARDWARE_NOTES.md:172–179. The pinned RE2 reports contain FM transport and GC6133/GC6153 camera code, plus BT protocol/patch code; they do not establish component population or successful operation on this board. Historical physical audio remains at DSP INIT; Bluetooth has no confirmed ACK/RX; camera sensor identity is unresolved. | Phase 1 records capability evidence and unknowns. Keep peripheral functionality disabled until board-specific evidence establishes it; do not classify firmware-present but physically unverified hardware as NOT_APPLICABLE. |
