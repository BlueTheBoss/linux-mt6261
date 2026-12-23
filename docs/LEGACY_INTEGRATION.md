# Legacy integration

The detached gitlink at `references/re-mt6261` pins the original repository
to `630d5e3652751ba615e855f7d25c2177e86890c7`. It is a read-only reference
by project convention. The independent repository stays authoritative for
BareOS. The root repository tracks only the gitlink and the original URL.
The optional submodule checkout includes the legacy project's tracked
binaries, including stock dumps. Keep those files in the submodule and any
additional captures in private storage. The kernel build does not need it.

```sh
git submodule update --init -- references/re-mt6261
git -C references/re-mt6261 rev-parse HEAD
git -C references/re-mt6261 status --short
```

| Component at pinned revision | Disposition and rationale |
|---|---|
| `mediatek_flash/mtk_dump.c:270–330,572–610` and `Makefile:1–18` | Reference host USB transport, framing and error handling. The host program has a libusb backend and a serial backend. Flash and generic memory operations belong outside the Phase 1 interface. Its directory contains an Unlicense notice. Confirm headers and payload provenance individually before reuse. |
| `lava_flasher.py:22–43,145–201,441–472` | Reference SYSRAM bounds checks and the reported RAM boot flow. Reject the combined interactive flash UI and its BareOS build assumptions for the Linux loader. |
| `serial_mon.py:1–110`, `lava_dbg.py:2–20,81–115` | Reference blocking/timeout and CDC/bulk transport behavior. The serial monitor depends on POSIX termios and libusb via ctypes. BareOS v2 line framing, command semantics and register writes stay with BareOS. |
| `firmware/tools/psram_capture.py:1–15,28–60,160–235` | Reference bounded bulk receive and integrity checks. Capture is device-to-host, requires a specialized legacy payload and processes proprietary firmware. It provides no Linux image uploader. |
| `firmware/boot/`, `firmware/hal/`, `firmware/main.c`, `firmware/Makefile` | Reference hardware declarations, timing and ordering. Linker scripts describe placement in those images only. See the hardware ledger for pinned line references. |
| `firmware/kernel/port/{port.c,port_arm.S,mem.S}` | Reference interworking, exception state and aligned memory access. FreeRTOS scheduling, stacks, allocators and assembly routines stay in the reference. |
| `docs/{STOCK_RE,HW_PROBES,HARDWARE_NOTES,DESIGN,SCHEDULER}.md`, `docs/reports/INDEX.md`, `MPU_RESEARCH.md`, `CHANGELOG.md` | Reference historical context and failures. Give built code precedence for current firmware behavior and retain the evidence distinction between static analysis and reported board observations. |
| Simulator, bundled binaries, stock firmware analysis tools and dumps | Outside the Linux build and loader. Keep reference artifacts in their original repository. |

No repository-wide legacy license notice was found at the pinned revision.
The Phase 1 documentation references behavior in the source without copying
legacy code. Future extraction requires checking file-level copyright,
dependencies and attribution first. The Linux patches and defconfigs derive
from the pinned GPL-2.0-only Linux source.
