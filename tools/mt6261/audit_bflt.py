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
DEFAULT_NOMMU_PAGE_SIZE = 4096
DEFAULT_MAX_SHARED_LIBS = 1


def nommu_private_mapping(text_len: int, data_len: int, bss_len: int,
                          stack_size: int, reloc_count: int,
                          flags: int, page_size: int = DEFAULT_NOMMU_PAGE_SIZE,
                          max_shared_libs: int = DEFAULT_MAX_SHARED_LIBS,
                          exec_extra_stack_bytes: int = 0) -> dict:
    """Model Linux 3.18 binfmt_flat's initial private mapping request.

    MT6261's standard configuration has 4 KiB pages and
    CONFIG_BINFMT_SHARED_FLAT disabled (one shared-library slot). The loader
    page-aligns this request, then NOMMU do_mmap_private() calls
    alloc_pages(GFP_KERNEL, get_order(len)). The bFLT header's stack_size is
    only a lower bound for an ordinary exec: load_flat_binary() also adds the
    argv strings, argv/envp pointer arrays, and alignment reserve. Supply that
    extra byte count when known; the default report is explicitly a minimum.
    """
    if page_size <= 0 or page_size & (page_size - 1):
        raise ValueError("page_size must be a positive power of two")
    if max_shared_libs < 1:
        raise ValueError("max_shared_libs must be positive")
    if exec_extra_stack_bytes < 0:
        raise ValueError("exec_extra_stack_bytes must not be negative")
    bss_stack_extra = bss_len + stack_size + exec_extra_stack_bytes
    relocation_extra = reloc_count * 4
    extra = max(bss_stack_extra, relocation_extra)
    in_ram = bool(flags & (BFLT_FLAG_RAM | BFLT_FLAG_GZIP))
    text_mapping_bytes = text_len if in_ram else 0
    requested = (text_mapping_bytes + data_len + extra +
                 max_shared_libs * 4)
    page_aligned = (requested + page_size - 1) & ~(page_size - 1)
    page_count = page_aligned // page_size
    order = (page_count - 1).bit_length()
    block_bytes = page_size << order
    return {
        "mapping_type": "full_ram_copy" if in_ram else "xip_text_plus_ram_data",
        "page_size_bytes": page_size,
        "max_shared_libs": max_shared_libs,
        "text_mapping_bytes": text_mapping_bytes,
        "exec_extra_stack_bytes": exec_extra_stack_bytes,
        "request_scope": ("including_supplied_exec_extra_stack"
                          if exec_extra_stack_bytes else
                          "minimum_excludes_exec_argv_env_stack"),
        "bss_plus_stack_bytes": bss_stack_extra,
        "relocation_extra_bytes": relocation_extra,
        "extra_bytes": extra,
        "requested_bytes_before_page_align": requested,
        "page_aligned_mmap_bytes": page_aligned,
        "buddy_allocation_order": order,
        "buddy_block_bytes": block_bytes,
    }


def parse_bflt_header(data: bytes, page_size: int = DEFAULT_NOMMU_PAGE_SIZE,
                      max_shared_libs: int = DEFAULT_MAX_SHARED_LIBS,
                      exec_extra_stack_bytes: int = 0) -> dict:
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
    text_size = data_start - BFLT_HEADER_SIZE
    data_size = data_end - data_start
    bss_size = bss_end - data_end
    mapping = nommu_private_mapping(data_start, data_size, bss_size,
                                    stack_size, reloc_count, flags,
                                    page_size, max_shared_libs,
                                    exec_extra_stack_bytes)
    return {
        "magic": magic.decode("ascii"),
        "rev": rev,
        "file_size": len(data),
        "entry": entry,
        "text_size": text_size,
        "data_start": data_start,
        "data_size": data_size,
        "data_end": data_end,
        "bss_size": bss_size,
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
        "nommu_private_mapping": mapping,
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def audit_bflt(path: Path, max_ram_bytes: int = 512 * 1024,
               min_stack_bytes: int = 2048,
               page_size: int = DEFAULT_NOMMU_PAGE_SIZE,
               max_shared_libs: int = DEFAULT_MAX_SHARED_LIBS,
               exec_extra_stack_bytes: int = 0) -> dict:
    data = path.read_bytes()
    info = parse_bflt_header(data, page_size, max_shared_libs,
                             exec_extra_stack_bytes)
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
    parser.add_argument("--page-size", type=int, default=DEFAULT_NOMMU_PAGE_SIZE,
                        help="target NOMMU page size (default: MT6261 4096)")
    parser.add_argument("--max-shared-libs", type=int,
                        default=DEFAULT_MAX_SHARED_LIBS,
                        help="CONFIG_BINFMT_SHARED_FLAT slot count (default: MT6261 1)")
    parser.add_argument("--exec-extra-stack-bytes", type=int, default=0,
                        help="known exec argv/env/alignment stack overhead; default reports minimum")
    args = parser.parse_args(argv)
    report = audit_bflt(args.binary, args.max_ram_bytes, args.min_stack_bytes,
                        args.page_size, args.max_shared_libs,
                        args.exec_extra_stack_bytes)
    sys.stdout.write(json.dumps(report, indent=2, sort_keys=True) + "\n")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
