# Linux MT6261 NOMMU

An experimental Linux NOMMU port for the MediaTek MT6261 in the Lava A3 feature
phone. Linux kernel source is supplied separately and is not vendored here.
Hardware reports, provenance, and open questions are tracked in
[docs/HANDOFF.md](docs/HANDOFF.md).

The project baseline is **Linux 3.18.140**, selected by the owner. Hardware
feasibility remains unverified; the handoff document records the evidence and
checks needed before claiming a successful boot.

## Build setup

The official Linux `v3.18.140` source is checked out at
`build/linux-3.18.140` (ignored by Git); this is the default `KERNEL_SRC`. A
matching ARM Linux cross-compiler is also required. The defaults are
`ARCH=arm` and `CROSS_COMPILE=arm-linux-gnueabi-`; override them to match your
toolchain. The kernel tree must already have a configuration suitable for the
target before `make build` can produce an image.

```sh
make check-env
make menuconfig
make build JOBS=4
```

Build output goes to `build/` by default. Set `BUILD_DIR` to use another output
directory. The wrapper checks that the supplied source tree reports kernel
version 3.18.140, then passes `ARCH`, `CROSS_COMPILE`, and the output directory to
its make system.

## Port status

This is an experimental bring-up. A target configuration, boot flow, memory
map, interrupt controller, timer, UART, and board-specific peripheral support
still need to be established and documented. Do not treat a generic ARM kernel
configuration as evidence that the MT6261 can boot Linux.

Record the exact kernel revision and toolchain used for each build. Keep
hardware-specific findings and known limitations in the repository as they are
confirmed.

## License

This project is licensed under GPL-2.0-only. See [LICENSE](LICENSE).
