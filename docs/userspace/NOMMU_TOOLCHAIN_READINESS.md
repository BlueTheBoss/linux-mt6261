# ARM NOMMU userspace toolchain readiness

Status: `HOST_RESEARCHED`; reproducible target toolchain remains `BLOCKED` by
unavailable source/toolchain artifacts on this host. This is a build-path
assessment, not a successful toolchain build.

## Repository evidence

The current kernel/userspace build host has the pinned `arm-none-eabi-gcc`
16.2 and Binutils 2.47 toolchain used for freestanding kernel and diagnostic
artifacts. That toolchain does not provide Linux headers, a Linux C library,
`elf2flt`, or a target BusyBox. The current minimal `/init` is freestanding
assembly and does not establish a C userspace ABI.

The 2026-12-26 host recheck again found no `buildroot`, `elf2flt`, `flthdr`,
`arm-linux-gnueabi-gcc`, `arm-linux-musleabi-gcc`, or
`arm-linux-uclinux-uclibcgnueabi-gcc` command. A bounded search under `/usr`,
`/opt`, and `/var/cache` found no Buildroot, BusyBox, uClibc-ng, or elf2flt
source archives. Earlier source retrieval was blocked by host DNS. No source
was fetched and no network restriction was bypassed. The only matching
compiler command remains `/usr/bin/arm-none-eabi-gcc`; the installed packages
are `arm-none-eabi-gcc 16.2.0-1` and `arm-none-eabi-binutils 2.47-1`. They do
not provide Linux target headers or a target libc.

## Evidence-backed candidate route

Buildroot is a plausible reproducible integration point for generating a
cross-toolchain and minimal root filesystem. Its upstream manual supports
stored Buildroot, BusyBox, uClibc, kernel, and board-specific configurations;
it also documents `make legal-info` for license/source inventory. The
upstream Buildroot elf2flt integration change states that selecting the FLAT
binary format makes the GCC/toolchain build bring in elf2flt, and limits that
format to architectures elf2flt supports, including ARM. The current elf2flt
project README lists ARM among supported targets and describes the `.gdb`
sidecar output. uClibc-ng upstream describes support for ARM Linux systems
without an MMU. These facts establish a viable candidate path, not proof that
a particular current release builds or runs correctly with this old kernel.

Candidate configuration goals, to be resolved against an acquired and pinned
Buildroot release:

1. 32-bit little-endian ARM; no MMU; ARM-state/Thumb support only as required
   by selected application code; soft-float ABI.
2. Select a conservative instruction baseline accepted by the existing
   kernel ABI and verify generated code against ARM7EJ-S/ARMv5TEJ. Do not
   infer ABI compatibility solely from the processor name.
3. Select a no-MMU executable format supported by the exact Linux 3.18.140
   kernel config. FLAT/bFLT is the first candidate because the existing kernel
   already executes a bFLT init. Verify `CONFIG_BINFMT_FLAT`, relocation
   modes, endianness, stack and GOT handling before using generated binaries.
4. Use uClibc-ng with the matching no-MMU/FLAT configuration and statically
   link BusyBox initially. Do not assume `fork`, shared libraries, `mmap`, or
   ordinary MMU process semantics.
5. Start from a minimal BusyBox config and a tiny initramfs. Record the
   uncompressed and compressed filesystem sizes, executable stack/heap needs,
   kernel memory delta, bFLT relocation table, and runtime free memory.
6. Save the Buildroot defconfig, uClibc config, BusyBox config, source hashes,
   license inventory and exact build command in the repository. Run the
   resulting ARM executables in LavEmu before queuing a physical RAM boot.

Buildroot documents a default 4 KiB FLAT stack and notes it cannot be enlarged
at runtime. The BusyBox/init stack size therefore must be selected from actual
runtime needs and recorded as a build input, not left as an unexamined default.

## Compatibility gates before adoption

- Pin exact Buildroot, GCC, Binutils, uClibc-ng, elf2flt and BusyBox revisions.
- Confirm the selected Buildroot revision still offers ARM no-MMU FLAT and
  that its bundled elf2flt/Binutils combination builds. Historical Buildroot
  reports document ARM elf2flt and Binutils-version regressions, so a green
  generic Buildroot build is not assumed.
- Inspect `readelf`, `objdump`, FLAT header, relocation records, entry, stack
  size, GOT/PIC flags and every emitted instruction. Reject unsupported
  instructions or ABI/relocation modes.
- Execute a libc syscall smoke test, then BusyBox `sh` and selected applets in
  LavEmu using the actual target files. Verify `exec`, process model, TTY,
  procfs and mount behavior against this kernel.
- Measure memory on the 4 MiB guest limit. Do not use host RAM as a proxy.
- Keep the current diagnostic `/init` configuration as a separate known-good
  recovery path until target execution is verified.

## Sources

- [Buildroot manual: configuration storage and reproducibility](https://www.buildroot.org/downloads/manual/manual.html#_storing_the_buildroot_configuration)
- [Buildroot manual: FLAT stack-size variable and legal information](https://www.buildroot.org/downloads/manual/manual.html#_generic_package_reference)
- [Buildroot upstream elf2flt integration change, July 2022](https://lists.buildroot.org/pipermail/buildroot/2022-July/708614.html)
- [elf2flt upstream README](https://github.com/uclinux-dev/elf2flt)
- [uClibc-ng upstream README](https://github.com/wbx-github/uclibc-ng)
- [Buildroot ARM FLAT configuration source reference](https://gitlab.com/buildroot.org/buildroot/-/blob/2022.02-rc3/arch/Config.in)
- [Buildroot report on ARM elf2flt/Binutils compatibility history](https://lists.busybox.net/pipermail/buildroot/2020-March/263547.html)

The upstream references above were rechecked on 2026-12-26. The elf2flt
upstream README lists ARM among supported targets, and uClibc-ng documents
MMU-less Linux support. These establish candidate project capability, not a
locally buildable or kernel-compatible toolchain. They do not substitute for
pinning and building the selected source revisions locally.
