#!/usr/bin/env python3
"""Report disk sizes, ARM ELF layout and a conservative staging estimate."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys

out = Path(sys.argv[1])
cross = os.environ.get("CROSS_COMPILE", "arm-none-eabi-")
elf = out / "vmlinux"
boot = out / "arch/arm/boot"
wrapper = boot / "compressed/vmlinux"
image = boot / "Image"
zimage = boot / "zImage"


def tool(name, *args):
    return subprocess.check_output([cross + name, *args], text=True)


def symbols(path):
    return {
        fields[2]: int(fields[0], 16)
        for line in tool("nm", "-n", str(path)).splitlines()
        if len(fields := line.split()) == 3
    }


for path in (elf, image, zimage, boot / "compressed/piggy.gzip"):
    print(f"{path.name}: {path.stat().st_size} bytes  SHA-256 {hashlib.sha256(path.read_bytes()).hexdigest()}")

for path in (elf, wrapper):
    print(tool("size", str(path)), end="")
    print(tool("readelf", "-W", "-h", "-l", "-S", "-A", str(path)), end="")

kernel = symbols(elf)
compressed = symbols(wrapper)
resident = kernel["_end"] - kernel["_text"]
wrapper_ram = compressed["_end"] - compressed["_start"]
stack_end = next(
    int(line.split()[3], 16) + int(line.split()[2], 16)
    for line in tool("objdump", "-h", str(wrapper)).splitlines()
    if len(line.split()) > 5 and line.split()[1] == ".stack"
)
staging = stack_end - compressed["_start"] + 65536
print(f"Kernel linked span (_text to _end): {resident} bytes")
print(f"Decompressor span through BSS: {wrapper_ram} bytes")
print(f"Decompressor staging including stack and 64 KiB heap: {staging} bytes")
print(f"Conservative disjoint kernel plus staging: {resident + staging} bytes")
print(f"Decompression destination: {compressed.get('zreladdr', 0):#010x}")
