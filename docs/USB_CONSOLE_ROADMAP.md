# MT6261 Linux USB console path

## Current status

The first bFLT userspace probe now reaches a complete `write()` return on the
physical device. The next requirement for an interactive shell is a Linux USB
device controller plus a tty-facing gadget function. BootROM connectivity and
the legacy firmware USB console do not provide Linux with a live TTY after the
RAM handoff.

## Legacy hardware evidence

The pinned reference is `re-mt6261` commit
`630d5e3652751ba615e855f7d25c2177e86890c7`.

- `firmware/hal/mt6261.h:186-209` places the controller at `0xA0900000`,
  documents byte-wide global/indexed endpoint registers, FIFO ports and the
  controller configuration register. USB PHY controls are at `0xA09108C0`
  and `0xA09108C4`.
- `firmware/hal/usb_serial.c:131-159` defines a CDC ACM device with EP0,
  bulk EP1 IN/OUT and interrupt EP2 IN.
- `firmware/hal/usb_serial.c:244-270` resets the address/EP0, configures
  EP1, enables the pull-up, and enables bus reset/suspend/resume events.
- `firmware/hal/usb_serial.c:1186-1250` documents clock-gate, UPLL/PHY and
  controller setup. `docs/HARDWARE_NOTES.md:235-240` reports cold-boot CDC
  enumeration as `/dev/ttyACM0` and hot-replug recovery as hardware-tested in
  BareOS.

These are verified legacy-firmware findings, not Linux RAM-handoff results.
The legacy code also owns polling/service state and firmware-specific console
protocol behavior. It has not been copied into the Linux tree.

## Linux 3.18.140 compatibility finding

The upstream MUSB implementation is not a drop-in driver for the observed
MT6261 register interface. Linux `drivers/usb/musb/musb_io.h:44-52` performs
raw 16-bit accesses for its endpoint maximum-packet and CSR helpers;
`musb_regs.h:282-286` describes 16-bit endpoint registers at logical offsets
`0x00`, `0x02`, `0x04` and `0x06`. The legacy MT6261 map instead exposes
separate byte registers in an indexed window at controller offsets
`0x10` through `0x17`: TXMAXP `+0x10`, TXCSR1/2 `+0x11/+0x12`, RXMAXP
`+0x13`, RXCSR1/2 `+0x14/+0x15`, and count `+0x16/+0x17`. A normal raw 16-bit
access can combine adjacent control and size registers. A platform selection
alone is not sufficient; register width and endpoint-window translation must
be adapted and audited first.

The active core config has `CONFIG_USB_SUPPORT` and `CONFIG_TTY` disabled.
Linux `USB_G_SERIAL` in `drivers/usb/gadget/legacy/Kconfig` depends on TTY
and the gadget composite stack. It still requires a working UDC. Merely
turning on `USB_G_SERIAL` or generic MUSB would not create a usable console.

## Phase 5.3 architecture decision — generic gadget serial

The verified UDC exposes EP0 and EP1 bulk IN/OUT. It serializes access to the
shared indexed EP1 register view, and the host has verified alternating IN and
OUT transfers. A TTY keeps read requests queued while output is being sent,
so simultaneous queued traffic remains a hardware validation item. The UDC
does not yet expose EP2; legacy BareOS source configures a separate 16-byte
interrupt IN endpoint for CDC ACM notifications, but no Linux EP2 transaction
or IRQ status mapping is verified.

Use the existing Linux `g_serial` composite gadget in generic bulk mode for
the first terminal. This uses the proven EP1 pair and Linux `u_serial` TTY
glue, while avoiding an unverified CDC ACM notification endpoint. The
MT6261-specific patch defaults `g_serial` to generic mode; other architectures
retain upstream's CDC ACM default. Expected device identity is `0525:a4a6`.
On a Linux host, bind the generic serial adapter with
`modprobe usbserial vendor=0x0525 product=0xa4a6`, which creates a `ttyUSB*`
device. The current host lacks that module, so
`tools/mt6261/usb_serial_terminal.c` provides a small libusb terminal fallback
that claims interface 0 and moves bytes over the same bulk endpoints without
a host kernel module. This generic serial interface is test infrastructure,
not the future LavOS product identity. CDC ACM can be reconsidered after EP2
is implemented and verified.

The dedicated `mt6261_usb_serial_defconfig` enables TTY, `USB_G_SERIAL`,
devtmpfs, procfs and the existing MT6261 UDC, with Gadget Zero disabled. Its
small relocation-free bFLT `/init` mounts devtmpfs and procfs, opens
`/dev/ttyGS0`, and provides a repeated command loop. `uname` reads
`/proc/version`; `meminfo`, `interrupts` and `uptime` stream their live procfs
files; `dmesg` uses `SYSLOG_ACTION_READ_ALL`. The greeting, prompt, `help`,
`uname`, `meminfo`, `interrupts`, advancing `uptime`, and live `dmesg` output
have been observed over the physical connection. GPT1 and USB interrupt
counters advanced across commands. Duplicated portions of some procfs output
remain visible in separate USB IN completions, so sustained terminal data
integrity is still unproven.

The generic serial gadget uses Linux `u_serial`'s fixed 16-request RX/TX
queues and 8 KiB TX circular buffer (Linux 3.18.140
`drivers/usb/gadget/function/u_serial.c`). The verified diagnostic bFLT image
is 1,836 bytes with a 2 KiB stack; it uses 128-byte input and 512-byte log
buffers. A later isolated keypad image extends that init and is tracked
separately. Runtime `/proc/meminfo` reported 3,016 KiB total, 1,876 KiB free,
and 1,724 KiB available in one hardware session. The serial raw Image is
977,504 bytes; ELF text/data/BSS are 901,788/72,492/48,336 bytes. These values
do not establish boot-time peak memory or long-duration stability.

For host testing after boot, use the session's USB monitor to see `0525:a4a6`,
then run `sudo modprobe usbserial vendor=0x0525 product=0xa4a6`. Read the
attached `ttyUSB*` path from `dmesg` or `find /dev -maxdepth 1 -name
'ttyUSB*' -print`, and connect with `picocom -b 115200 /dev/ttyUSBN`. This
command path is fish-compatible. Host driver availability and permissions
must be checked on the development PC.

## Architecture decision — MT6261 UDC over Linux gadget API

Choose path B: a compact MT6261-specific PIO UDC registered with
`usb_add_gadget_udc()`. Keep Linux's gadget/composite and CDC ACM function
above it; the MT6261 driver will implement only hardware endpoint operations,
control-stage plumbing, reset/suspend/resume, and bounded FIFO service.

Reasons:

- Linux 3.18's MUSB access helpers are raw register reads/writes, not
  per-platform offset/width callbacks. The MT6261 byte-wide indexed window and
  different global interrupt-enable offsets require changing generic MUSB
  assumptions as well as adding SoC glue.
- The currently evidenced MT6261 hardware profile is a fixed small device
  endpoint set. It needs EP0, EP1 IN/OUT and EP2 IN for the legacy CDC
  descriptor, not host mode, OTG, DMA, or MUSB's broad controller modes.
- The gadget API already provides the portable endpoint request and class
  driver interface. A device-specific UDC avoids a second CDC/protocol stack
  while isolating controller-specific register access from Linux MUSB.

The UDC should expose the legacy endpoint identities: EP1 bulk IN `0x81`, EP1
bulk OUT `0x01`, and EP2 interrupt IN `0x82`. EP2's 16-byte maximum-packet
configuration is present in legacy source, but its interrupt-enable/status
bit and actual notification transfer have not been demonstrated. The
conventional endpoint-number bit mapping in the MUSB status register is a
working hypothesis until host enumeration and an ACM notification transfer
verify it. Do not claim this endpoint operational before that test.

## Hardware evidence and open behavior

From pinned legacy `firmware/hal/usb_serial.c` and `mt6261.h`:

- Controller base is `0xA0900000`; controller reset is byte write `0x80`
  then `0x00` at `+0x0f`. The legacy cold sequence enables UPLL bit 0, clears
  PHY CON4 bit 15, sets PHY CON0 bit 11, waits about 10 ms, resets the
  controller, clears FADDR, and configures POWER/pull-up. This is verified in
  BareOS startup, not after Linux RAM handoff.
- USB gate is `CLKGATE_CTL1_CLR` (`0xA0010324`) bit 2. USB IRQ is CIRQ source
  `0x19`; legacy registration sets its sensitivity, routes it to IRQ rather
  than FIQ, and unmasks it. Linux currently masks this source until a driver
  requests it.
- Global endpoint interrupt status is read at `+0x02`; OUT status at `+0x04`;
  USB bus status at `+0x06`. Legacy code reads these registers during service.
  The exact status clearing semantics should be confirmed from observed Linux
  behavior before adding retries or writes.
- EP0 setup/data uses the EP0 CSR at indexed `+0x11` and FIFO `+0x20`.
  EP1 has byte registers at `+0x10..+0x17` and FIFO `+0x24`; FIFO byte
  transfers are used in verified legacy CDC operation. EP1 OUT is acknowledged
  by writing zero to its CSR1 after consuming the reported count. EP0 has
  distinct SOUTPKTRDY/DATAEND/SETUPEND handling in the legacy code.
- EP1 is configured for 64-byte bulk in both directions. EP2 is configured
  for 16-byte IN. EP0 max packet is 64 bytes in the descriptor. Legacy setup
  handles GET_DESCRIPTOR, SET_ADDRESS, SET_CONFIGURATION, GET_STATUS, CDC
  line coding and control-line state; Linux gadget composite code will own
  class and descriptor policy in LavOS.
- BareOS uses `usb_service()` polling from its main loop and calls it in
  `usb_isr()` when the IRQ source fires. Linux must service bounded PIO work
  in its IRQ path and complete queued Linux gadget requests without sleeping.

## Implementation and validation order

0. Historical attach-only probe: patch 0012 and
   `configs/mt6261_usb_attach_probe_defconfig`. It applies the legacy clock
   gate, UPLL, PHY and reset sequence, waits a bounded 10 ms using GPT4, then
   enables the documented pull-up. EP0 and USB IRQ service remain disabled,
   so this probe can only test host-observed attachment and failed descriptor
   requests. Host compilation does not demonstrate physical PHY operation.
   The ordinary minimal defconfig remains unchanged.
1. Patch 0013 adds an opt-in MT6261-specific PIO UDC using byte-wide USB
   register accesses, the fixed EP0/EP1 register layout and CIRQ source 25.
   It uses Linux's gadget UDC API and exposes EP0 plus EP1 bulk endpoint
   objects. Patch 0014 adds bounded PIO request handling for both directions
   and changes the indexed EP1 MODE bit around FIFO access. The configured
   first Gadget Zero (`0525:a4a0`) enumerated on hardware and is distinct from
   BootROM (`0e8d:0003`). EP2 notifications and CDC ACM are not implemented.
2. The UDC lifecycle includes the legacy-documented USB gate, UPLL/PHY,
   bounded GPT4 settling wait, controller reset, interrupt enables and
   pull-up. It explicitly drops the pull-up before reset so the host gets a
   fresh connection rather than retaining BootROM's device instance. These
   register operations are source-derived; Linux enumeration now verifies the
   resulting device path, but not every controller status bit independently.
3. The driver delegates setup requests to the bound Linux gadget driver and
   delays SET_ADDRESS application until the status-IN completion. Fixed
   trace values at `0x3008` record UDC entry, PHY ready, controller ready,
   pull-up, bus reset, SETUP, response and configuration stages. The trace is
   in PSRAM. It was an initial bring-up aid; host collection remains limited.
4. Linux enumeration and EP0 descriptor/configuration exchange passed on
   hardware. EP1 bulk OUT and IN then passed 21 paired payload checks against
   Gadget Zero source/sink configuration 3, across 1–4095 byte OUT requests
   and 4096-byte IN reads.
5. Patch 0015 selected Linux generic `g_serial` over CDC ACM. The physical
   gadget enumerated as `0525:a4a6`; the device TTY and a userspace diagnostic
   command loop worked. Actual procfs and `dmesg` data were observed, and
   `/proc/uptime` and IRQ counts progressed.
6. The queue-depth-16 serial image duplicated part of the known 112-byte
   `txprobe` response. Reanalysis of retained q1 traces with
   `usb_trace_audit.py` found four exact responses in USB-005, then two exact
   responses of three in USB-006; the first USB-006 reply contained one extra
   48-byte B transfer. Queue depth one reduces but does not eliminate the
   failure. Arbitrary payloads, prolonged traffic, and physical cable
   reconnect remain untested. The default depth-16 configuration is unchanged.
   The gadget TTY is not a printk console; logs are retrieved from the kernel
   buffer by userspace.
7. Source inspection found a specific race candidate: `ep1_kick_in()` used
   only `TXPKTRDY` to decide whether a packet was still pending, while the
   request offset is advanced later in `ep1_in_done()`. A newly queued request
   can call the kick function after hardware clears `TXPKTRDY` but before the
   completion IRQ advances `actual`, resubmitting the same offset. Patch 0021
   makes the software `in_flight` flag authoritative until the completion
   handler clears it. The candidate built and passed the ARM/layout audit at
   default g_serial queue depth; hardware validation remains pending. This
   is a source-supported hypothesis, not a confirmed root cause or fix.
8. LavEmu now has an opt-in delayed EP1 completion-IRQ stress profile. A
   matched source build with patch 0021 reversed duplicated the `help`
   response across two ACKed IN packets and failed transcript integrity under
   a deterministic 512-instruction `TXPKTRDY`-clear/IRQ gap. The guarded build
   completed four commands and 20 IN ACK packets without an error. This
   validates the stimulus and guard in the model; the delay is synthetic, not
   a hardware timing model, and physical USB-007 remains pending. Full hashes
   and captures are in `docs/emulation/KERNEL_BOOT.md`.

A polling-only private printk transport remains deferred. The generic gadget
TTY and buffered kernel-log retrieval work, but a registered printk console is
a separate change. BusyBox is blocked by the missing compatible NOMMU
userspace toolchain.

The captured boot log still includes `Warning: unable to open an initial
console.` The serial initramfs does not create a `/dev/console` node, and the
generic gadget TTY is not registered as a kernel console. The warning occurs
before `/init` mounts devtmpfs, so it is currently expected and does not
prevent the userspace TTY command loop. Removing it properly requires a real
console backend and early node setup; naming `ttyGS0` as a console alone is
not supported by this gadget.

## Validation gates

- Controller reset, PHY and pull-up sequence completes under Linux without
  disturbing the established RAM boot.
- A Linux UDC handles a host bus reset and EP0 descriptor/address/configuration
  requests correctly.
- EP1 bulk traffic is bidirectional and bounded under reconnects. Basic
  payload-checked transfers passed; reset/reconnect stress remains open.
- Generic `g_serial` TTY transfers bidirectionally. At the default queue depth
  16, a traced response duplicated bytes in separate IN completions. At queue
  depth 1, USB-005 had four exact probes and USB-006 had two exact replies of
  three attempts; one reply repeated the B packet. Patch 0021 has a
  source-derived guard candidate at default depth 16; its hardware test is
  USB-007. Arbitrary payload, prolonged traffic, and cable reconnect
  validation remain open.
- Actual procfs and kernel-log output is returned by repeated userspace
  commands. `/proc/version`, `/proc/meminfo`, `/proc/interrupts`, advancing
  `/proc/uptime`, and `dmesg` have been observed. USB data duplication remains
  a reliability issue.
- `/dev/ttyGS0` transfers data to and from userspace. It currently runs a tiny
  command loop rather than a complete shell.

No persistent installation is implemented by this roadmap. BareOS remains
pinned and unchanged. Patch 0013 enumerated as Linux Gadget Zero; patch 0014
passed bidirectional EP1 PIO payload checks; later serial-gadget work exposed
a userspace TTY and actual Linux diagnostics. Reset/reconnect stress, EP2
notification support, CDC ACM, BusyBox and sustained uncorrupted serial output
remain unverified. The host currently sees no MT6261 USB device; see
`PENDING_HARDWARE_TESTS.md` LIVE-001 for a no-reboot runtime snapshot when the
gadget is again enumerated.
