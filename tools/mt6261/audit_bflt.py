#!/usr/bin/env python3
"""Audit ARM NOMMU bFLT v4 executables for LavOS compatibility."""

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

BFLT_MAGIC = b"bFLT"
BFLT_FLAG_RAM = 0x01
BFLT_FLAG_GOTPIC = 0x02
BFLT_FLAG_GZIP = 0x04
BFLT_FLAG_GZDATA = 0x08
BFLT_FLAG_KTRACE = 0x10
BFLT_HEADER_SIZE = 64


def parse_bflt_header(data: bytes) -> dict:
    if len(data) < BFLT_HEADER_SIZE:
        raise ValueError(f"file too small for bFLT header: {len(data)} bytes")
    (
        magic,
        rev,
        entry,
        data_start,
        data_end,
        bss_end,
        stack_size,
        reloc_start,
        reloc_count,
        flags,
        build_date,
    ) = struct.unpack_from(">4s10I", data, 0)
    if magic != BFLT_MAGIC:
        raise ValueError(f"bad bFLT magic: {magic!r}")
    if rev != 4:
        raise ValueError(f"unsupported bFLT revision: {rev} (expected 4)")
    if entry < BFLT_HEADER_SIZE or entry >= data_start:
        raise ValueError(f"entry 0x{entry:x} outside [0x{BFLT_HEADER_SIZE:x}, 0x{data_start:x})")
    if data_start > data_end or data_end > bss_end:
        raise ValueError("invalid bFLT segment ordering")
    compressed = bool(flags & (BFLT_FLAG_GZIP | BFLT_FLAG_GZDATA))
    if not compressed:
        expected_end = reloc_start + reloc_count * 4
        if expected_end > len(data):
            raise ValueError(
                f"bFLT truncated: reloc table ends at {expected_end}, file is {len(data)}"
            )
    return {
        "magic": magic.decode("ascii"),
        "rev": rev,
        "file_size": len(data),
        "entry": entry,
        "text_size": data_start - BFLT_HEADER_SIZE,
        "data_start": data_start,
        "data_size": data_end - data_start,
        "data_end": data_end,
        "bss_size": bss_end - data_end,
        "bss_end": bss_end,
        "stack_size": stack_size,
        "reloc_start": reloc_start,
        "reloc_count": reloc_count,
        "flags": flags,
        "flags_decoded": [
            name
            for bit, name in (
                (BFLT_FLAG_RAM, "RAM"),
                (BFLT_FLAG_GOTPIC, "GOTPIC"),
                (BFLT_FLAG_GZIP, "GZIP"),
                (BFLT_FLAG_GZDATA, "GZDATA"),
                (BFLT_FLAG_KTRACE, "KTRACE"),
            )
            if flags & bit
        ],
        "build_date": build_date,
        "estimated_ram_bytes": (bss_end - BFLT_HEADER_SIZE) + stack_size,
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def audit_bflt(path: Path, max_ram_bytes: int = 512 * 1024,
               min_stack_bytes: int = 2048) -> dict:
    data = path.read_bytes()
    info = parse_bflt_header(data)
    issues = []
    if info["stack_size"] < min_stack_bytes:
        issues.append(f"stack_size {info['stack_size']} < minimum {min_stack_bytes}")
    if info["estimated_ram_bytes"] > max_ram_bytes:
        issues.append(
            f"estimated_ram_bytes {info['estimated_ram_bytes']} > budget {max_ram_bytes}"
        )
    if (info["flags"] & BFLT_FLAG_RAM) == 0 and (info["flags"] & BFLT_FLAG_GOTPIC) == 0:
        issues.append("neither RAM nor GOTPIC flag set")
    info["path"] = str(path)
    info["issues"] = issues
    info["passed"] = not issues
    return info


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--max-ram-bytes", type=int, default=512 * 1024)
    parser.add_argument("--min-stack-bytes", type=int, default=2048)
    args = parser.parse_args(argv)
    report = audit_bflt(args.binary, args.max_ram_bytes, args.min_stack_bytes)
    sys.stdout.write(json.dumps(report, indent=2, sort_keys=True) + "\n")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
