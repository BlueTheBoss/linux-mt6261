# Linux MT6261 NOMMU

Experimental Linux port for the MediaTek MT6261 in the Lava A3. The baseline
is **Linux 3.18.140**. Phase 1 builds and measures an AT91X40 ARM7TDMI NOMMU
reference on the host. MT6261 boot and hardware support are unverified. The Phase 2 raw Image targets the
MT6261 and uses a separate RAM handoff stage.

## Build the reference kernel

Install the [pinned cross tools and host prerequisites](docs/toolchains/README.md),
then run from a clean checkout:

```sh
make check-env
make build JOBS=4
make size-report
```

The wrapper fetches the official stable tag when necessary and verifies its
commit and SHA-256 of the Git tar archive. It applies the
[tracked patch series](patches/README.md) in a generated source directory.
The default output is `build/out/at91x40-reference/`. Source and output are
ignored by Git. `KERNEL_SRC` can point to an existing clean and pinned
checkout. Use `BUILD_DIR` for independent output folders.

Every build starts with the tracked minimal defconfig. To build the fuller
original AT91X40 reference, use
`CONFIG=configs/at91x40_reference_defconfig` and a separate `BUILD_DIR`.
For experiments, run `make menuconfig`, save the output `.config` to a
separate file and pass it as `CONFIG`. This keeps the build input explicit.

## Build the native MT6261 raw Image

`make mt6261-audit` builds and audits the raw Image and produces offline
RAM handoff artifacts. See the [Phase 2 bring-up report](docs/MT6261_BRINGUP.md)
for measured sizes, the provisional memory map and hardware gates. See the
[LavProbe debugging plan](docs/DEBUG_ARCHITECTURE.md) for work after bring-up.

## Phase 1 reports

- [Legacy repository and host tools](docs/LEGACY_INTEGRATION.md)
- [Hardware evidence](docs/HARDWARE_EVIDENCE.md) and [known issues](docs/KNOWN_HARDWARE_ISSUES.md)
- [CPU compatibility](docs/CPU_COMPATIBILITY.md) and [RAM boot architecture](docs/BOOT_ARCHITECTURE.md)
- [Reference build measurements and memory feasibility](docs/MEMORY_FEASIBILITY.md)
- [Long-term LavOS storage and memory architecture](docs/STORAGE_AND_MEMORY.md)
- [LavOS design specification and SVG references](docs/design/README.md)
- [Original handoff](docs/HANDOFF.md)

## License

GPL-2.0-only. See [LICENSE](LICENSE). The reference submodule retains its
original provenance and terms.
