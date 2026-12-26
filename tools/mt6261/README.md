# MT6261 host and USB bring-up tools

`lavos_boot.py` performs a RAM-only boot and retains artifact readbacks,
command output, timeline and unprivileged host USB events under
`build/out/<build>/hardware/<session>/`. It never issues flash-write commands.
The default post-jump observation is 300 seconds; set
`--observe-seconds 600` for the slower current userspace path.

For the Phase 5.1 EP0 test, build with
`configs/mt6261_usb_ep0_defconfig`. The expected Linux test identity is
`0525:a4a0` (Gadget Zero), distinct from BootROM `0e8d:0003`. A host add event
or a successful `jump_da` response alone is not proof of enumeration. Look
for post-jump descriptor success in the host kernel log and a matching USB
sysfs device. The session keeps `usb-udev.log`, `usb-before.txt`,
`usb-after.txt`, and `boot-timeline.txt`; missing `udevadm` or
restricted `dmesg` access is recorded without requiring root.

For Phase 5.2, boot the EP1 image with `--wait-for-gadget`; this exits as soon
as sysfs sees `0525:a4a0` instead of waiting the full maximum timeout. Then
run the compiled `usb_bulk_echo` against Gadget Zero source/sink configuration 3.
The test must be run only after booting the EP1 image, not the EP0-only image.

`usb_bulk_echo.c` uses host libusb-1.0 to select Gadget Zero source/sink
configuration 3, discover its bulk endpoints, send zero-filled, short-terminated
OUT payloads at several sizes three times, then read the gadget's 4096-byte
zero source. Gadget Zero's default source/sink pattern checks that OUT bytes
are zero; a bad OUT payload should stall that endpoint. Build it with:

```sh
cc -std=c11 -O2 -Wall -Wextra $(pkg-config --cflags libusb-1.0) \
  tools/mt6261/usb_bulk_echo.c $(pkg-config --libs libusb-1.0) \
  -o build/out/mt6261-usb-ep1/host-tools/usb_bulk_echo
```

The test may need elevated host permissions to open the USB device node. The
first attempt's generic `device ... not openable` result can be a host libusb
permission failure; retry the host utility with `sudo` before treating it as a
device-side failure. The EP1 image passed three rounds of all OUT sizes and
verified 4096-byte IN reads on the Lava A3. EP2 notifications and CDC ACM
remain unverified.

## Generic USB serial terminal

Build the dedicated serial image with:

```sh
make build CONFIG="$PWD/configs/mt6261_usb_serial_defconfig" \
  BUILD_DIR="$PWD/build/out/mt6261-usb-serial" \
  MT6261_BUILD_DIR="$PWD/build/out/mt6261-usb-serial"
```

This config uses native Linux `g_serial` in generic bulk mode (`0525:a4a6`)
because only EP1 bulk IN/OUT are verified. On a Linux host, after Linux
enumerates, bind the generic USB serial driver:

```fish
sudo modprobe usbserial vendor=0x0525 product=0xa4a6
```

Use the device path printed by the host kernel, or list candidates with:

```fish
find /dev -maxdepth 1 -name 'ttyUSB*' -print
```

If `picocom` is installed, connect with `picocom -b 115200 /dev/ttyUSB0`
(substitute the path actually reported by the host). Otherwise the repository
includes a Python standard-library terminal:

```fish
python3 tools/mt6261/serial_terminal.py /dev/ttyUSB0
```

The terminal exits on Ctrl-C. The device's bFLT `/init` mounts devtmpfs and
procfs and provides `help`, `uname`, `meminfo`, `interrupts`, `uptime`, and
`dmesg` commands. This serial image is experimental until the physical TTY,
userspace greeting, repeated commands and reconnect behavior pass.

If the host kernel has no `usbserial` module, use the libusb bridge instead.
Compile it with the host's existing libusb development package:

```fish
cc -std=c11 -O2 -Wall -Wextra -Werror (pkg-config --cflags libusb-1.0) tools/mt6261/usb_serial_terminal.c (pkg-config --libs libusb-1.0) -pthread -o build/out/mt6261-usb-serial/host-tools/usb_serial_terminal
```

Then run `sudo ./build/out/mt6261-usb-serial/host-tools/usb_serial_terminal`.
It configures `0525:a4a6`, claims the generic bulk interface, reads device
output in a worker thread and sends interactive host input to bulk OUT. It
uses no host TTY node or kernel module.
Pass `--trace` to print each completed bulk IN/OUT transfer and its bytes to
stderr. This is useful for locating duplicated or missing data; omit it during
normal use because it prints command contents.

LavEmu's scripted EP1 completion-race test accepts an explicit delay using
`--usb-host-serial-race --usb-ep1-completion-delay N` (0 through 10,000,000
guest instructions). This changes only the synthetic ACK-to-completion-IRQ
ordering; it is not a physical latency setting.

For the USB-007 default-depth EP1 guard test, after the candidate Linux image
enumerates as `0525:a4a6`, this harness automates ten `txprobe` commands and
one `meminfo` query. It captures raw terminal bytes and USB completion traces,
then checks each response with `usb_trace_audit.py`:

```fish
sudo python3 tools/mt6261/usb_serial_regression.py --bridge build/out/mt6261-usb-serial/host-tools/usb_serial_terminal --output-dir build/out/mt6261-usb-serial-ep1guard/hardware/usb-007-regression --count 10 --timeout 60
```

Run it only after Linux enumerates. It does not enter BootROM, reset the
phone, or write persistent storage. The device userspace greeting is sent
only when it first opens `/dev/ttyGS0`; after a host reconnect the process can
be waiting for input without repeating it. The harness waits two seconds for
the normal prompt, then sends `help` and verifies its response as a reconnect
synchronization step. Host orchestration tests cover both startup modes;
device-side extended results remain hardware-pending.

## Disposable virtual NOR install check

`virtual_nor_install.py` audits one named manifest placement and emits a
plan-only JSON result by default. `--apply-virtual` is an explicit request to
write a separate COW sidecar against a disposable regular file; it requires
the overlay to be empty and all destination bytes to be erased, then verifies
the virtual readback. There is no USB-device or physical-flash backend.
Synthetic tests use temporary files:

```fish
python3 tools/mt6261/test_virtual_nor_install.py -v
```

`gfh_scan.py` performs a read-only, bounded inventory of structurally
plausible `FILE_INFO` headers in a regular firmware/container file. It reports
offsets, declared extents and metadata only; it does not extract payloads,
authenticate signatures, or determine bootability. Input defaults to a 64 MiB
maximum scan size.

```fish
python3 tools/mt6261/gfh_scan.py path/to/firmware.bin
python3 -m unittest tools.test_gfh_scan -v
```
