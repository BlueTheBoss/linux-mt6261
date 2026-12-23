# Reference build toolchain

The x86_64 Arch Linux toolchain pin is in
[`toolchains/arm-none-eabi.lock`](../../toolchains/arm-none-eabi.lock).
Use GCC `arm-none-eabi-gcc 16.2.0-1` and Binutils
`arm-none-eabi-binutils 2.47-1`. The tools report GCC 16.2.0 and
Binutils 2.47.20260726. The lock includes package SHA-256 digests. Install
the exact packages from the Arch Linux Archive or an existing package cache,
checking the digests and normal distro signatures before installation.
A cross prefix may be set with `CROSS_COMPILE=/path/to/bin/arm-none-eabi-`.
The bare metal toolchain builds the freestanding kernel. This pin says
nothing about compatibility with future NOMMU userspace.

Host prerequisites are Git, GNU Make, GCC and native Binutils, Python 3,
Perl, GNU patch, `bc`, gzip, tar and coreutils. Menuconfig also needs
ncurses development files. The measured host used Arch GCC 16.2.1
(20260810) and bc 1.08.2. The report records additional host tool versions.
Package dependencies are supplied by the host distribution. Package
checksums identify a known toolchain distribution. Environment validation
checks the executable versions and target and does not inspect installation
provenance.

GNU assembler rejected the historical ARM section syntax on the first build.
Patch 0001 updates the three declarations used here. Patch 0002 makes the
out-of-tree decompressor BSS lookup independent of whether its output
subdirectory already exists. The compiler and linker still emit warnings on
this old tree, including legacy pointer and format diagnostics and RWX ELF
segments. Successful linking is not execution validation.
