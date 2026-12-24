#!/usr/bin/env python3
"""Build a relocation-free ARM EABI bFLT init and its Kbuild cpio manifest."""

import argparse
import os
from pathlib import Path
import struct
import subprocess
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    if any(ch.isspace() for ch in str(output)):
        parser.error("the Kbuild cpio manifest requires an output path without whitespace")

    cross = os.environ.get("CROSS_COMPILE", "arm-none-eabi-")
    source = Path(__file__).with_name("init.S")
    with tempfile.TemporaryDirectory() as scratch:
        obj = Path(scratch) / "init.o"
        binary = Path(scratch) / "init.text"
        subprocess.run([cross + "as", "-march=armv5te", "-o", obj, source], check=True)
        relocs = subprocess.check_output([cross + "objdump", "-r", obj], text=True)
        if "RELOCATION RECORDS" in relocs:
            raise SystemExit("init must use position-independent code with no relocations")
        subprocess.run([cross + "objcopy", "-O", "binary", "-j", ".text", obj, binary],
                       check=True)
        code = binary.read_bytes()

    # bFLT v4 network-order header, followed by ARM little-endian .text.
    # Empty data, BSS and relocation tables. FLAT_FLAG_RAM copies the image.
    header_size = 64
    end = header_size + len(code)
    header = struct.pack(">4s15I", b"bFLT", 4, header_size, end, end, end,
                         1024, end, 0, 1, 0, 0, 0, 0, 0, 0)
    init = output / "init"
    init.write_bytes(header + code)
    init.chmod(0o755)
    (output / "initramfs.list").write_text(
        f"file /init {init} 0755 0 0\n"
        "dir /dev 0755 0 0\n"
        "nod /dev/console 0600 0 0 c 5 1\n"
        "nod /dev/kmsg 0600 0 0 c 1 11\n"
        "dir /proc 0555 0 0\n"
    )
    print(f"{init.stat().st_size} bytes: {init}")


if __name__ == "__main__":
    main()
