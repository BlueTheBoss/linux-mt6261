# Native uClibc-ng 64-bit formatting check

Updated: 2026-12-27

## Result

The reported `%llu` failure was **not reproduced** with the current pinned
ARMv5TE/ARM EABI toolchain and uClibc-ng 1.0.50. The actual Linux guest probe
passed signed and unsigned 32-bit formatting, signed and unsigned 64-bit
formatting, and a mixed variadic call. Exact output and artifact identities are
in [native-libc-fmt64-guest.json](../evidence/optimization/native-libc-fmt64-guest.json).

The old `test_fmt64()` in `tools/mt6261/userspace/lavtest.c` was not a 64-bit
formatting test: it divided `4,200,000,000` by `1,000,000`, cast the result to
`unsigned long`, and formatted `4200` using `%lu`. That check cannot diagnose
`%llu`, variadic register alignment, or 64-bit formatting. The probe added here
tests those cases directly and writes each result to the Linux kernel log.

Since the current exact compiler/libc/ABI combination produced all expected
strings in actual guest execution, there is no evidence for changing uClibc-ng,
CRT0, or the calling convention. This result does not rule out a failure in a
different call site or binary; retain the original failing input if that case
needs to be reproduced. Emulator validation is not physical acceptance.

## Reproduction

From the repository root:

```sh
tools/mt6261/toolchain/lavos-cc -o build/out/libc-fmt64/libc_fmt64_probe.bflt tools/mt6261/userspace/libc_fmt64_probe.c
cat > build/out/libc-fmt64/initramfs.list <<'EOF'
dir /dev 0755 0 0
file /init /home/armevox/linux-mt6261/build/out/libc-fmt64/libc_fmt64_probe.bflt 0755 0 0
EOF
make build CONFIG=/home/armevox/linux-mt6261/configs/mt6261_hardware_acceptance_defconfig BUILD_DIR=/home/armevox/linux-mt6261/build/out/libc-fmt64 MT6261_BUILD_DIR=/home/armevox/linux-mt6261/build/out/libc-fmt64 MT6261_INITRAMFS_LIST=/home/armevox/linux-mt6261/build/out/libc-fmt64/initramfs.list JOBS=4
python3 tools/mt6261/run_libc_fmt64_guest.py build/out/libc-fmt64 build/out/synthetic-sd-1024.img --instructions 45000000 --result build/out/libc-fmt64/guest-result.json
```

The native bFLT probe uses `snprintf` with `%d`, `%u`, `%lld`, `%llu`, then a
mixed `%d|%llu|%u|%lld|%d` call. It stays alive after reporting so the host
harness can inspect the Linux 3.18 printk buffer. The guest was run in LavEmu
with a disposable read-only virtual SD fixture. Host elapsed time is reported
only as emulator runtime and is not target timing.

## Validation evidence

- Probe bFLT: 16,920 bytes; SHA-256
  `ed3ca58eaa72a2880209fd7c94a2e28e683678a1c5483592e4468c59f52c823e`.
- Linux guest Image: 1,591,648 bytes; SHA-256
  `3d658c823592d60834d9fe437614ede648dd2d162fb85898daa672b72aebf3ca`.
- Guest execution: 45,004,241 instructions, 64.356 seconds host time,
  `error=null`, 31 virtual MSDC commands, all five formatting checks and final
  `LIBC-FMT64: PASS`.
- Compiler: `arm-none-eabi-gcc (Arch Repository) 16.2.0`;
  Binutils `2.47.20260726`.
- uClibc-ng: 1.0.50; `libc.a` SHA-256
  `ad02a52f946b570a12aebd905dff02944e47072de235d833a48c9f14118fae31`.
- Validation level: actual Linux guest in LavEmu; physical hardware not tested.
