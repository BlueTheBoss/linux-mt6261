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

The attached `mt6261_udc.c` test path is not a serial console yet. EP1 bulk
requests, CDC ACM notification endpoint support and a tty shell are future
steps after EP0 has been verified on hardware.
