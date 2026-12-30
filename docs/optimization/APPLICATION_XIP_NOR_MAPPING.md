# Application XIP over the reviewed NOR window

## Implemented mapping

Linux 3.18.140 already contains the direct mapping machinery needed by NOMMU
applications. `fs/romfs/mmap-nommu.c` checks the requested file pages and MTD
extent, then calls `mtd_get_unmapped_area()`. The built in `map_rom` driver
returns its CPU address plus the checked offset and rejects writes with
`-EROFS`. MTD ROM devices advertise direct executable and read-only mapping
capabilities. The non-RAM `binfmt_flat` path maps the file through `vm_mmap()`
and allocates initialized data, BSS, and stack in RAM.

The MT6261 board registration added in patch 0048 exposes only
`0x10191000..0x101FBFFF` as an opt-in `map_rom` device. That is NOR offsets
`0x191000..0x1FC000`, a 438,272-byte region. The resource ends before the
settings pool, and does not include the boot area, kernel image, or reported
FTL/NVRAM and calibration regions. MTD ROMFS support is enabled for that
configuration. Conventional block-backed ROMFS remains selectable.

The optional kernel trace records actual bFLT text, entry, data, BSS, stack,
argument, and environment addresses. It is compiled only with
`CONFIG_MT6261_APP_XIP_NOR`.

## Actual guest result

The disposable 4 MiB virtual NOR fixture contains deterministic ROMFS at
`0x10191000..0x101957ff`. The read-only MTD resource is
`0x10191000..0x101fbfff`; it stays inside the reviewed application window and
does not overlap the protected pool. Linux mounted it as ROMFS and rejected a
write-open. The fixture and placement manifest are deterministic.

The original 156-byte zero-relocation application remains a useful negative
case. Its first BSS store derived a NOR address instead of using the RAM BSS
allocation, and the saved failure record preserves that exact fault.

An isolated uClibc-ng PIC profile then produced a 17,432-byte GOTPIC bFLT:

- text: 16,892 bytes, linked for the reviewed NOR text address
  `0x10191140`;
- initialized data plus GOT: 376 bytes in RAM;
- BSS: 2,108 bytes in RAM;
- runtime relocations: 25, all writable data relocations;
- PIC base: `r10`, initialized by Linux 3.18 ARM NOMMU `start_thread` to
  `mm->start_data`.

The actual Linux guest ran the application twice. Both application PCs and
entry addresses were `0x10191140` in virtual NOR. The trace placed initialized
data, BSS, and stack in RAM on each run. The app checked `argc`, arguments,
environment and `getenv`, initialized data, zeroed BSS, a helper call, `printf`,
a direct `write` system call, and exit status zero. Both captured output
records matched, and each process exited with status 0.

The guest mapped all **16,892 bytes of executable text from NOR** and copied
**0 text bytes into RAM** for each process. This is the measured per-process
text residency avoided in the guest; no physical `MemFree` delta or NOR timing
was measured. The run used the disposable NOR fixture and the ARM926 Unicorn
candidate, so it is actual Linux guest validation, not physical ARM7EJ-S
acceptance. The small PIC libc application passes the virtual execution
contract; physical application XIP remains pending.

The configured BusyBox source was then rebuilt against the isolated PIC libc
profile. The 218,148-byte GOTPIC bFLT has 213,836 bytes of text, 3,796 bytes of
initialized data, 3,900 bytes of BSS, 113 writable-data relocations, and no
text relocations. It fits in the 438,272-byte reviewed virtual NOR window. An
actual Linux guest mounted its ROMFS read-only and executed the BusyBox `true`
applet twice with the entry PC and all 213,836 text bytes in NOR; initialized
data, BSS, and stack remained in RAM, and 0 text bytes were copied to RAM per
process. The guest result is recorded in
[`application-xip-nor-guest.json`](../evidence/optimization/application-xip-nor-guest.json).

The earlier run checked only BusyBox `true`. A follow-up GOTPIC build enables
Hush standalone applet re-execution through its direct-NOR path and now runs
two `echo | grep` pipelines in the actual Linux guest. The shell and four
echo/grep applet executions all map text at `0x10191140`; each uses a 32 KiB
private allocation block, with no BusyBox text copied to RAM. See
[`busybox-gotpic-hush-pipeline-guest.json`](../evidence/optimization/busybox-gotpic-hush-pipeline-guest.json).
This validates that pipeline workload only, not every BusyBox applet or all
shell features. Physical ARM7EJ-S execution, product-rootfs discovery,
protected-region review, recovery compatibility, and measured physical memory
savings remain pending.

## Reproduction

From the repository root, these commands build the freestanding coordinator,
the deterministic NOR fixture, and the dedicated app-XIP kernel image, then
run actual Linux against virtual NOR:

```fish
python3 tools/mt6261/toolchain/build_pic_uclibc_profile.py
python3 tools/mt6261/toolchain/build_pic_libc_xip_app.py build/out/app-xip-pic-libc
python3 tools/mt6261/toolchain/build_busybox_pic_xip.py --jobs 4
python3 tools/mt6261/build_app_xip_probe.py build/out/app-xip-guest
python3 tools/mt6261/build_app_xip_nor_fixture.py build/out/app-xip-pic-libc/app_xip_pic_libc.bflt build/out/app-xip-guest/virtual-nor.img --romfs build/out/app-xip-guest/app.romfs --manifest build/out/app-xip-guest/placement.json
cp configs/mt6261_app_xip_defconfig build/out/app-xip-guest/.config
set PREPARED_SRC /tmp/lavos-prepared-linux-3.18.140
$PREPARED_SRC/scripts/config --file build/out/app-xip-guest/.config --set-str INITRAMFS_SOURCE "$PWD/build/out/app-xip-guest/initramfs.list"
env LC_ALL=C TZ=UTC KBUILD_BUILD_USER=builder KBUILD_BUILD_HOST=mt6261-build KBUILD_BUILD_TIMESTAMP='2026-12-23 00:00:00 UTC' KBUILD_BUILD_VERSION=1 KCONFIG_NOTIMESTAMP=1 make -C $PREPARED_SRC O="$PWD/build/out/app-xip-guest" ARCH=arm CROSS_COMPILE=arm-none-eabi- olddefconfig
env LC_ALL=C TZ=UTC KBUILD_BUILD_USER=builder KBUILD_BUILD_HOST=mt6261-build KBUILD_BUILD_TIMESTAMP='2026-12-23 00:00:00 UTC' KBUILD_BUILD_VERSION=1 KCONFIG_NOTIMESTAMP=1 make -C $PREPARED_SRC O="$PWD/build/out/app-xip-guest" ARCH=arm CROSS_COMPILE=arm-none-eabi- -j4 Image
python3 tools/mt6261/run_app_xip_guest.py build/out/app-xip-guest build/out/app-xip-guest/virtual-nor.img build/out/app-xip-guest/placement.json --instructions 150000000 --result build/out/app-xip-guest/pic-libc-result.json
python3 tools/mt6261/test_app_xip_nor_fixture.py
```

The complete current guest log, old freestanding failure, and PIC application
measurements are in
[`application-xip-nor-guest.json`](../evidence/optimization/application-xip-nor-guest.json).

### BusyBox Hush pipeline follow-up

The following build uses the isolated BusyBox GOTPIC profile with Hush's
standalone applet dispatch and a disposable virtual NOR fixture. The prepared
source path is the current pinned, patched Linux tree. No physical NOR is
accessed.

```fish
python3 tools/mt6261/toolchain/build_busybox_pic_xip.py --jobs 4 --standalone-shell
python3 tools/mt6261/build_app_xip_probe.py build/out/app-xip-busybox-pipeline --busybox-pipeline
python3 tools/mt6261/build_app_xip_nor_fixture.py build/out/app-xip-pic-libc/busybox-pic-xip.bflt build/out/app-xip-busybox-pipeline/virtual-nor.img --romfs build/out/app-xip-busybox-pipeline/app.romfs --manifest build/out/app-xip-busybox-pipeline/placement.json
mkdir -p build/out/app-xip-busybox-pipeline
cp build/out/app-xip-busybox/.config build/out/app-xip-busybox-pipeline/.config
set PREPARED_SRC build/prepared/linux-3.18.140
$PREPARED_SRC/scripts/config --file build/out/app-xip-busybox-pipeline/.config --set-str INITRAMFS_SOURCE "$PWD/build/out/app-xip-busybox-pipeline/initramfs.list"
make -C $PREPARED_SRC O="$PWD/build/out/app-xip-busybox-pipeline" ARCH=arm CROSS_COMPILE=arm-none-eabi- olddefconfig
make -C $PREPARED_SRC O="$PWD/build/out/app-xip-busybox-pipeline" ARCH=arm CROSS_COMPILE=arm-none-eabi- -j4 Image
python3 tools/mt6261/run_app_xip_guest.py build/out/app-xip-busybox-pipeline build/out/app-xip-busybox-pipeline/virtual-nor.img build/out/app-xip-busybox-pipeline/placement.json --expect-busybox-pipeline --instructions 50000000 --result build/out/app-xip-busybox-pipeline/result.json
```

The exact run identity and guest observations are in
[`busybox-gotpic-hush-pipeline-guest.json`](../evidence/optimization/busybox-gotpic-hush-pipeline-guest.json).

## Patch base note

Patch 0048 is in `patches/series`. Clean replay of patches 0001–0048 passed
with `patch -p1 --batch --forward --fuzz=0` against the pinned Linux 3.18.140
source. The patch SHA-256 is recorded in the guest evidence JSON.
