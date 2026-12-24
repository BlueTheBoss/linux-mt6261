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

## Recommended implementation order

1. Add an MT6261 UDC implementation that starts with only EP0 enumeration and
   the EP1 bulk IN/OUT endpoints needed for CDC ACM. Use the documented legacy
   byte accesses, USB clock/PHY sequence and reset handling. Keep endpoint
   queues bounded and use the established Linux CIRQ path. Avoid DMA initially.
2. Validate host enumeration and repeated host bus reset while Linux remains
   alive. Use read-only register observations and transfer readback where the
   device allows it. Do not infer successful USB operation from an LED or
   host-side USB presence alone.
3. Connect the UDC to Linux 3.18.140 gadget infrastructure and `g_serial` so
   the host receives a standard CDC ACM TTY. This keeps the next line discipline
   and console behavior in native Linux.
4. Update the tiny init to attach a shell to `/dev/ttyGS0` after a
   NOMMU-compatible shell is available. First validate the tty with a small
   userspace read/write probe. Then measure the BusyBox/bFLT runtime and
   memory budget before enabling a shell configuration.

A polling-only early printk implementation is not the preferred immediate
step now that PID 1 and a syscall have been reached. USB still requires EP0
control handling, bus reset recovery, endpoint FIFO service, clock/PHY bring-up
and a host re-enumeration cycle; a second private logging protocol would add
work without itself providing the requested TTY. If UDC integration proves too
large, a bounded polling backend can be reconsidered as an isolated first
transport experiment.

## Validation gates

- Controller reset, PHY and pull-up sequence completes under Linux without
  disturbing the established RAM boot.
- A Linux UDC handles a host bus reset and EP0 descriptor/address/configuration
  requests correctly.
- EP1 bulk traffic is bidirectional and bounded under reconnects.
- The host enumerates a standard CDC ACM device after Linux takes control.
- `/dev/ttyGS0` transfers data to and from userspace; only then attach a shell.

No USB Linux driver or persistent installation is implemented by this
roadmap. BareOS remains pinned and unchanged.
