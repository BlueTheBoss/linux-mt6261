#!/usr/bin/env python3
"""Build the Stage 3A PIC bFLT filesystem probe init and initramfs manifest."""

import argparse
import os
from pathlib import Path
import struct
import subprocess
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--fs-type", choices=("romfs", "ext2", "vfat"), default="romfs")
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    if any(ch.isspace() for ch in str(output)):
        parser.error("output path must not contain whitespace")

    cross = os.environ.get("CROSS_COMPILE", "arm-none-eabi-")
    source = Path(__file__).with_name("fs_probe.S")
    with tempfile.TemporaryDirectory() as scratch:
        obj = Path(scratch) / "fs-probe.o"
        binary = Path(scratch) / "fs-probe.text"
        flags = []
        if args.fs_type == "ext2":
            flags = ["--defsym", "FS_EXT2=1"]
        elif args.fs_type == "vfat":
            flags = ["--defsym", "FS_VFAT=1"]
        subprocess.run([cross + "as", "-march=armv5te", *flags, "-o", obj, source], check=True)
        relocs = subprocess.check_output([cross + "objdump", "-r", obj], text=True)
        if "RELOCATION RECORDS" in relocs:
            raise SystemExit("fs_probe must use position-independent code with no relocations")
        subprocess.run([cross + "objcopy", "-O", "binary", "-j", ".text", obj, binary], check=True)
        code = binary.read_bytes()

    header_size = 64
    end = header_size + len(code)
    header = struct.pack(">4s15I", b"bFLT", 4, header_size, end, end, end,
                         2048, end, 0, 1, 0, 0, 0, 0, 0, 0)
    init = output / "init"
    init.write_bytes(header + code)
    init.chmod(0o755)
    (output / "initramfs.list").write_text(
        f"file /init {init} 0755 0 0\n"
        "dir /dev 0755 0 0\n"
        "dir /proc 0555 0 0\n"
        "dir /sys 0555 0 0\n"
        "dir /mnt 0755 0 0\n"
    )
    print(f"{init.stat().st_size} bytes ({args.fs_type}): {init}")


if __name__ == "__main__":
    main()
