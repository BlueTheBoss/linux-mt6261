#!/usr/bin/env python3
"""Read-only structural audit of a MediaTek GFH FILE_INFO image."""

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

FILE_INFO_SIZE = 0x38
MAX_U32 = 0xFFFFFFFF


def audit(path: Path) -> dict:
    data = path.read_bytes()
    result = {
        "path": str(path),
        "size": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "structurally_valid": False,
        "warnings": [],
    }
    if len(data) < FILE_INFO_SIZE:
        raise ValueError("image is shorter than a GFH FILE_INFO header")
    if data[:4] != b"MMM\x01" or data[8:17] != b"FILE_INFO":
        raise ValueError("missing GFH FILE_INFO signature")
    header_len = struct.unpack_from("<I", data, 4)[0]
    file_type = struct.unpack_from("<H", data, 0x18)[0]
    flash_dev = data[0x1A]
    sig_type = data[0x1B]
    load_addr, file_len, max_size, offset, sig_len, jump_offset, attr = \
        struct.unpack_from("<7I", data, 0x1C)
    if file_len != len(data):
        raise ValueError(f"declared file_len {file_len} does not match actual {len(data)}")
    if header_len < FILE_INFO_SIZE or header_len > file_len:
        raise ValueError(
            f"declared GFH header length 0x{header_len:x} is outside the image")
    if offset < header_len or offset >= file_len:
        raise ValueError(f"payload offset 0x{offset:x} is outside the image")
    if jump_offset < offset or jump_offset + 4 > file_len:
        raise ValueError(f"jump offset 0x{jump_offset:x} is outside the image")
    if load_addr + jump_offset > MAX_U32:
        raise ValueError("load address plus jump offset overflows 32-bit address space")
    if load_addr + file_len > MAX_U32 + 1:
        raise ValueError("loaded image range overflows 32-bit address space")
    if sig_type == 0 and sig_len != 0:
        result["warnings"].append("unsigned header has nonzero sig_len")
    if sig_type != 0:
        result["warnings"].append(
            "signature is declared but this tool does not authenticate it")
    insn = struct.unpack_from("<I", data, jump_offset)[0]
    arm_branch = ((insn >> 25) & 7) == 5
    if not arm_branch:
        result["warnings"].append(
            f"entry word 0x{insn:08x} is not an ARM branch; bootability is unknown")
    result.update({
        "structurally_valid": True,
        "file_type": file_type,
        "flash_dev": flash_dev,
        "sig_type": sig_type,
        "sig_len": sig_len,
        "header_len": header_len,
        "load_addr": f"0x{load_addr:08x}",
        "entry_addr": f"0x{load_addr + jump_offset:08x}",
        "file_len": file_len,
        "max_size": max_size,
        "payload_offset": offset,
        "jump_offset": jump_offset,
        "attr": attr,
        "entry_word": f"0x{insn:08x}",
        "entry_is_arm_branch": arm_branch,
        "warning": "structural metadata only; does not establish bootloader acceptance or Linux bootability",
    })
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path, help="candidate file; opened read-only")
    parser.add_argument("--json", action="store_true", help="print machine-readable JSON")
    args = parser.parse_args()
    try:
        result = audit(args.image)
    except (OSError, ValueError, struct.error) as exc:
        print(f"gfh_audit: {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        for key, value in result.items():
            print(f"{key}: {value}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
