#!/usr/bin/env python3
"""Write an integrity manifest for locally built SYSRAM diagnostic stages."""

import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

directory = Path(sys.argv[1])
manifest = {}
for checkpoint in range(0, 10):
    path = directory / f"stage-{checkpoint}.bin"
    data = path.read_bytes()
    elf = directory / f"stage-{checkpoint}.elf"
    prefix = os.environ.get("CROSS_COMPILE", "arm-none-eabi-")
    header = subprocess.check_output([prefix + "readelf", "-h", "-A", str(elf)], text=True)
    if not re.search(r"^\s*Machine:\s+ARM\s*$", header, re.M) or not re.search(
        r"Tag_CPU_arch: v5TEJ?$", header, re.M
    ):
        raise SystemExit(f"{elf}: expected ARMv5TE ELF")
    listing = subprocess.check_output([prefix + "objdump", "-d", str(elf)], text=True)
    symbols = subprocess.check_output([prefix + "nm", "-n", str(elf)], text=True)
    sym = {
        fields[2]: int(fields[0], 16)
        for line in symbols.splitlines()
        if len(fields := line.split()) == 3 and re.fullmatch(r"[0-9a-fA-F]+", fields[0])
    }
    if re.search(r"\b(?:mcr|mrc|cdp|ldc|stc|dmb|dsb|isb|movw|movt|ldrex|strex)\b", listing):
        raise SystemExit(f"{elf}: unsupported CP15/coproc or post-v5 instruction found")
    if ("Disassembly of section .text:" not in listing or len(data) > 0x2000 or
            sym.get("_start") != 0x70008800 or sym.get("__stage_status") != 0x7000A800 or
            sym.get("__stage_end", 0) > 0x7000A800):
        raise SystemExit(f"{elf}: invalid or oversized SYSRAM stage")
    manifest[str(checkpoint)] = {
        "file": path.name,
        "size": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }
(directory / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
print(f"wrote {directory / 'manifest.json'}")
