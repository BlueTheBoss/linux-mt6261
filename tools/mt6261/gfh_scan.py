#!/usr/bin/env python3
"""Inventory structurally plausible GFH FILE_INFO headers in a regular file.

Only header metadata and file-offset relationships are emitted. This is a
read-only inventory aid, not signature authentication or proof of bootability.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import struct
import sys

FILE_INFO_SIZE = 0x38
CHUNK_SIZE = 64 * 1024
MAX_U32 = 0xffffffff
MAX_CANDIDATES = 1024
MAX_NESTED_RELATIONS = 65536


def _candidate(header: bytes, offset: int, container_size: int) -> dict:
    if len(header) != FILE_INFO_SIZE or header[:4] != b"MMM\x01":
        raise ValueError("not a complete GFH FILE_INFO signature")
    if header[8:17] != b"FILE_INFO":
        raise ValueError("GFH signature is not FILE_INFO")
    header_len = struct.unpack_from("<I", header, 4)[0]
    file_type, flash_dev, sig_type = struct.unpack_from("<HBB", header, 0x18)
    load_addr, file_len, max_size, payload_offset, sig_len, jump_offset, attr = \
        struct.unpack_from("<7I", header, 0x1c)
    if header_len < FILE_INFO_SIZE or header_len > file_len:
        raise ValueError("invalid declared header length")
    if file_len < FILE_INFO_SIZE or offset > container_size or \
            file_len > container_size - offset:
        raise ValueError("declared image range exceeds container")
    if payload_offset < header_len or payload_offset >= file_len:
        raise ValueError("invalid payload offset")
    if load_addr > MAX_U32 or file_len > MAX_U32 + 1 - load_addr:
        raise ValueError("loaded address range overflows 32-bit space")
    entry_valid = payload_offset <= jump_offset <= file_len - 4
    return {
        "container_offset": offset,
        "container_end": offset + file_len,
        "header_length": header_len,
        "file_length": file_len,
        "file_type": file_type,
        "flash_device": flash_dev,
        "signature_type": sig_type,
        "signature_length": sig_len,
        "load_address": load_addr,
        "entry_address": load_addr + jump_offset if entry_valid else None,
        "entry_offset_valid": entry_valid,
        "payload_offset": payload_offset,
        "jump_offset": jump_offset,
        "max_size_field": max_size,
        "attributes": attr,
    }


def scan(path: Path, max_bytes: int = 64 * 1024 * 1024) -> dict:
    if max_bytes <= 0:
        raise ValueError("max_bytes must be positive")
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, flags)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("input must be a regular file, not a device or pipe")
        if info.st_size > max_bytes:
            raise ValueError("input exceeds scan byte limit")
        digest = hashlib.sha256()
        candidates = []
        seen = set()
        position = 0
        tail = b""
        while position < info.st_size:
            raw = os.pread(fd, min(CHUNK_SIZE, info.st_size - position), position)
            if not raw:
                raise ValueError("short read while scanning input")
            digest.update(raw)
            block = tail + raw
            block_start = position - len(tail)
            search = 0
            while True:
                local = block.find(b"MMM\x01", search)
                if local < 0:
                    break
                offset = block_start + local
                search = local + 1
                if offset in seen or offset + FILE_INFO_SIZE > info.st_size:
                    continue
                seen.add(offset)
                header = os.pread(fd, FILE_INFO_SIZE, offset)
                try:
                    candidate = _candidate(header, offset, info.st_size)
                except ValueError:
                    continue
                if len(candidates) >= MAX_CANDIDATES:
                    raise ValueError("candidate count exceeds scanner limit")
                candidates.append(candidate)
            position += len(raw)
            tail = block[-(FILE_INFO_SIZE - 1):]

        nested = []
        ordered = sorted(candidates, key=lambda item: item["container_offset"])
        for parent in ordered:
            for child in ordered:
                if parent is child:
                    continue
                if (parent["container_offset"] < child["container_offset"] and
                        child["container_end"] <= parent["container_end"]):
                    nested.append({"parent_offset": parent["container_offset"],
                                   "child_offset": child["container_offset"]})
                    if len(nested) > MAX_NESTED_RELATIONS:
                        raise ValueError("nested range count exceeds scanner limit")
        return {"schema": "mtk-gfh-scan-v1", "container_bytes": info.st_size,
                "container_sha256": digest.hexdigest(), "candidate_count": len(ordered),
                "candidates": ordered, "nested_ranges": nested,
                "limitations": ["candidate headers are structural only",
                                 "signature bytes are not authenticated",
                                 "overlapping image ranges do not prove intended nesting",
                                 "bootloader acceptance and hardware boot are unknown"]}
    finally:
        os.close(fd)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("container", type=Path, help="regular file opened read-only")
    parser.add_argument("--max-bytes", type=lambda value: int(value, 0),
                        default=64 * 1024 * 1024)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        result = scan(args.container, args.max_bytes)
    except (OSError, ValueError) as exc:
        print(f"gfh_scan: {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        print("container_bytes: %d" % result["container_bytes"])
        print("container_sha256: %s" % result["container_sha256"])
        print("candidate_count: %d" % result["candidate_count"])
        for item in result["candidates"]:
            entry = ("0x%08x" % item["entry_address"]
                     if item["entry_offset_valid"] else "invalid-offset")
            print("offset=0x%08x end=0x%08x len=0x%x load=0x%08x entry=%s sig_type=%d" %
                  (item["container_offset"], item["container_end"], item["file_length"],
                   item["load_address"], entry, item["signature_type"]))
        for relation in result["nested_ranges"]:
            print("nested: 0x%08x contains 0x%08x" %
                  (relation["parent_offset"], relation["child_offset"]))
        print("bootability: unknown")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
