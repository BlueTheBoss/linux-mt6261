# ARM NOMMU userspace toolchain and execution status

Updated: 2026-12-26

Current status: **toolchain and native userspace are built and host-audited; selected native binaries are `EMULATOR_VALIDATED`; physical BusyBox, interactive hush and dedicated libc acceptance remain `HARDWARE_PENDING`.** The earlier toolchain-blocked note below is historical and was superseded by Stage 3 work.

## Active LavOS build path

The Stage 3 userspace path is built with the pinned host ARM bare-metal
compiler and a target uClibc-ng NOMMU sysroot. The compiler prefix is
`arm-none-eabi-`; generated Linux userspace is statically linked as bFLT and
does not use the bare-metal runtime. `tools/mt6261/userspace/lavos_crt0.S`
implements the verified bFLT process entry contract, and the repository's
`tools/mt6261/elf2bflt.py` converts the linked ELF to bFLT. This is the active
path; the separately downloaded Buildroot tree is an optional candidate and
has not supplied the accepted binaries.

| Component | Pinned / measured value | Evidence |
|---|---|---|
| Kernel target compiler | GCC `arm-none-eabi-gcc 16.2.0-1`; Binutils `2.47.20260726` | [toolchain pin](../toolchains/README.md), `toolchains/arm-none-eabi.lock` |
| Target ISA flags | `-march=armv5te -marm -msoft-float -Os`; no PIC/GOT assumption in the startup path | `tools/mt6261/toolchain/lavos-cc`, user build scripts and ARM audits |
| Linux headers | Installed from `build/prepared/linux-3.18.140` into ignored `build/toolchain-nommu/sysroot` | `tools/mt6261/toolchain/build_nommu_toolchain.sh` |
| C library | uClibc-ng `1.0.50`, static, ARM EABI, little-endian, no MMU, FLAT, no threads/locale/wchar/FPU | `configs/uclibc_mt6261_nommu_defconfig`; source archive SHA-256 `aed867251f4823a74ea5e3a3993d3a7c123280abe15e38dc206770c3968f21cf` |
| bFLT converter | LavOS `elf2bflt.py`; `elf2flt-2024.05` is present as research source but is not used by the active builds | `tools/mt6261/elf2bflt.py`, `lavos-cc` |
| BusyBox | `1.36.1`, static NOMMU, hush selected with interactive support in config | `tools/mt6261/toolchain/build_busybox_nommu.sh`; source archive SHA-256 `b8cc24c9574d809e7279c3be349795c5d5ceb6fdf19ca709f80cde50e47de314` |
| Optional Buildroot route | Source `2025.02.21` is cached; its defconfig selects GCC 12.x/Binutils 2.42 and an ARM926T profile. This route is not the active ARM7EJ-S artifact provenance and has not been validated as the project target toolchain. | `configs/buildroot_mt6261_nommu_defconfig`, `tools/mt6261/toolchain/build_buildroot_nommu.sh` |

The source archives and build trees live under ignored `build/toolchain-nommu/`.
Build scripts verify the uClibc-ng and BusyBox archive hashes. Do not distribute
the ignored build tree as a substitute for a source/license manifest.

## Current bFLT audit results

The following hashes identify the local artifacts audited on 2026-12-26. They
are build outputs under ignored `build/out/` and are not repository files.

| Artifact | Bytes | Stack | Relocations | Estimated RAM | SHA-256 | Audit |
|---|---:|---:|---:|---:|---|---|
| BusyBox 1.36.1 | 212,236 | 16,384 | 1,431 | 226,884 | `defa9f82abb4907562c75ff24e9f8ab32fc227ca9806aaebff9443499f977b19` | `audit_bflt.py` PASS |
| uClibc smoke | 19,856 | 8,192 | 117 | 27,720 | `16da92b83920f03dd5d19ed45faf23ae36b8fdbd461c69345e10e62e66c0d93b` | `audit_bflt.py` PASS |
| LavInit | 10,528 | 8,192 | 79 | 18,544 | `c8c06d6343aaa637db3ed3ad97eb1345d1eeb0f5da08c08369cfab80df4fedb1` | `audit_bflt.py` PASS |
| LavSH | 14,520 | 8,192 | 112 | 22,404 | `409b31b12e134cdb2cf94258817eb60afd4f24e10ef547f35f80dbac24940dff` | `audit_bflt.py` PASS |
| LavVM demo | 21,176 | 8,192 | 104 | 29,092 | `2bd05312ccfbf089d3f194db1635c52321b0e996da31636d998295ed3d876b01` | `audit_bflt.py` PASS |
| LXF1 target probe | 26,612 | 8,192 | 197 | 36,220 | `c7855e9fbfdd50ffa0077da1c3adcffeb4454f9a5b3980478b3250a41cc23fec` | `audit_bflt.py` PASS |

These host audits verify bFLT structure and memory estimates. They do not prove
execution. Actual guest results remain in [Stage 3 acceptance](../STAGE3_PROGRESS.md)
and the machine-readable guest reports under `build/out/`.

## Execution evidence and remaining gates

- BusyBox 1.36.1 executed in LavEmu from read-only SD ROMFS. The recorded
  commands covered `echo`, `uname`, `ls`, `hush -c` and a missing applet with
  expected status `127`. This validates those guest paths, not every applet.
- A retained interactive hush guest transcript exists in
  `docs/evidence/STAGE0_3/rootfs/emulator-hush-0c9059c3.json`: interactive
  `echo`, `true`/`false` status propagation, and a single-child command path
  passed in the minimal-recovery profile. The corresponding root-cause note is
  in `docs/STAGE0_3_CAMPAIGN_PROGRESS.md`: the earlier `SIGSEGV` was an
  `-ENOMEM` while loading a second RAM-copy BusyBox from an initramfs that
  already embedded BusyBox. Keeping BusyBox on the read-only SD ROMFS removed
  that specific failure. A three-instance Hush pipeline still exceeds
  contiguous NOMMU memory; pipelines and broader script/session workloads are
  not accepted.
- An isolated PIC/GOTPIC BusyBox XIP experiment later passed two `echo | grep`
  pipelines in an actual Linux LavEmu guest. Six BusyBox executions shared one
  NOR text mapping; each kept a 32 KiB private mapping for writable state and
  stack. Evidence is in
  `docs/evidence/optimization/busybox-gotpic-hush-pipeline-guest.json`. This
  does not integrate GOTPIC BusyBox into the product rootfs, establish a
  general applet sweep, or establish physical XIP behavior.
- `libc_smoke.bflt` passed actual guest checks for argc/argv/envp, allocation,
  errno, procfs, file I/O, clock, `vfork()` and `waitpid()` in
  `build/out/stage3b-libc-smoke-report.json` (`hardware_verified: false`).
- The physical `b7479550…` RAM boot verified LavInit/LavSH and native C/uClibc
  command execution over the Linux USB gadget. It did not execute the separate
  BusyBox, hush or libc smoke artifacts.
- `fork()` is not supported by NOMMU. The supported process creation pattern
  is `vfork()` followed by `execve()`; behavior must be tested against the
  exact kernel/libc pair.
- Do not generalize the minimal-recovery RAM-copy result to every initramfs or
  the GOTPIC pipeline result to the product. The RAM-resident image profile and
  number of concurrent bFLT instances determine contiguous allocation
  headroom; NOR XIP changes that memory demand but remains an isolated virtual
  experiment.
- ROMFS was mounted at `/mnt` and files executed from there. This is not an
  SD-backed primary root transition.

## Reproduction commands

Commands below use the repository root. The toolchain script only downloads
archives when its pinned local cache is missing; the BusyBox script likewise
checks the source archive before building.

```sh
tools/mt6261/toolchain/build_nommu_toolchain.sh
tools/mt6261/toolchain/build_busybox_nommu.sh build/out/busybox.bflt
tools/mt6261/toolchain/lavos-cc -o build/out/libc_smoke.bflt tools/mt6261/userspace/libc_smoke.c
python3 tools/mt6261/audit_bflt.py build/out/busybox.bflt --max-ram-bytes 524288 --min-stack-bytes 2048
python3 tools/lavos_acceptance.py --mode emulator --image build/out/mt6261-usb-dev-stage3/arch/arm/boot/Image --sd-image build/out/lavos-rootfs-sd.img --instructions 60000000 --result build/out/lavos-stage0-3-c01-c05-initial-guest.json
```

The exact guest acceptance command can take minutes and is bounded by the
runner. It never accesses physical USB, SD or NOR.

## Historical pre-Stage-3 assessment

The earlier version of this document recorded no local uClibc-ng, elf2flt or
BusyBox source and a DNS failure when source retrieval was attempted. That was
accurate for that earlier host snapshot. Stage 3 later added the versioned
sources, build scripts, bFLT outputs and emulator execution evidence above;
the historical host-search result is not a current blocker.

## License and distribution notes

The active toolchain/source packages have separate upstream licenses. BusyBox
is GPL-2.0; uClibc-ng is LGPL-2.1; the kernel and repository converter have
their own notices. Preserve source versions, configs, notices and applicable
corresponding-source obligations before distributing binaries. The private
legacy firmware dump and device-specific records are not build inputs for
these public bFLT artifacts and must not be added to public outputs.
