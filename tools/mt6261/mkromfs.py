#!/usr/bin/env python3
"""Deterministic pure-Python ROMFS v1 (-rom1fs-) image builder.

Matches Linux 3.18 fs/romfs/storage.c (big-endian, 16-byte aligned headers).
"""

import argparse
from dataclasses import dataclass, field
from pathlib import Path
import struct
from typing import Dict, List, Optional

ROMFS_MAGIC = b"-rom1fs-"

ROMFH_HRD = 0
ROMFH_DIR = 1
ROMFH_REG = 2
ROMFH_SYM = 3
ROMFH_EXEC = 8


def _align16(n: int) -> int:
    return (n + 15) & ~15


def _pad16(data: bytes) -> bytes:
    rem = len(data) & 15
    return data if rem == 0 else data + (b"\x00" * (16 - rem))


def _be32_checksum(data: bytes) -> int:
    """Return checksum word making sum of big-endian 32-bit words == 0 (mod 2^32)."""
    padded = data + (b"\x00" * ((4 - (len(data) & 3)) & 3))
    total = 0
    for (word,) in struct.iter_unpack(">I", padded):
        total = (total + word) & 0xFFFFFFFF
    return (-total) & 0xFFFFFFFF


@dataclass
class RomfsEntry:
    name: str
    kind: int  # ROMFH_DIR, ROMFH_REG, ROMFH_SYM, ROMFH_HRD
    mode: int = 0o644
    data: bytes = b""
    children: Dict[str, "RomfsEntry"] = field(default_factory=dict)
    target_offset: Optional[int] = None
    offset: int = 0


def _encode_name(name: str) -> bytes:
    raw = name.encode("utf-8")
    if b"\x00" in raw or not raw:
        raise ValueError(f"invalid ROMFS entry name: {name!r}")
    return _pad16(raw + b"\x00")


def _header_size(name: str) -> int:
    return 16 + len(_encode_name(name))


def _write_header(buf: bytearray, offset: int, nextfh: int, spec: int,
                  size: int, name: str) -> None:
    name_bytes = _encode_name(name)
    raw = struct.pack(">III", nextfh, spec, size) + b"\x00\x00\x00\x00" + name_bytes
    csum = _be32_checksum(raw)
    header = struct.pack(">IIII", nextfh, spec, size, csum) + name_bytes
    buf[offset:offset + len(header)] = header


def build_romfs_from_tree(root: RomfsEntry, volume_name: str = "lavos-romfs") -> bytes:
    """Serialize a RomfsEntry directory tree into a deterministic ROMFS image."""
    vol_bytes = _pad16(volume_name.encode("utf-8") + b"\x00")
    pos = 16 + len(vol_bytes)

    # First pass: compute offsets recursively.
    # For each directory, layout is: dir header, then ".", "..", then sorted children.
    layout: List[tuple] = []

    def assign_dir(entry: RomfsEntry, parent_offset: int, has_next_sibling: bool,
                   is_root: bool) -> int:
        nonlocal pos
        entry.offset = pos
        dir_offset = entry.offset
        if is_root:
            # Root directory starts directly with its "." entry, which MUST be
            # ROMFH_DIR (not ROMFH_HRD) so romfs_iget(sb, pos) does not loop.
            first_child_offset = pos
            children_items = sorted(entry.children.items(), key=lambda kv: kv[0])
            entry_nodes: List[RomfsEntry] = [
                RomfsEntry(name=".", kind=ROMFH_DIR, mode=0o755, target_offset=dir_offset),
                RomfsEntry(name="..", kind=ROMFH_HRD, target_offset=dir_offset),
            ]
            for _, child in children_items:
                entry_nodes.append(child)
        else:
            first_child_offset = pos + _header_size(entry.name)
            pos = first_child_offset
            children_items = sorted(entry.children.items(), key=lambda kv: kv[0])
            entry_nodes = [
                RomfsEntry(name=".", kind=ROMFH_HRD, target_offset=dir_offset),
                RomfsEntry(name="..", kind=ROMFH_HRD, target_offset=parent_offset),
            ]
            for _, child in children_items:
                entry_nodes.append(child)

        # Reserve header slots sequentially for this directory's children (depth-first
        # placement puts each child directory's subtree directly after its header).
        prev_idx: Optional[int] = None
        for idx, node in enumerate(entry_nodes):
            node_offset = pos
            node.offset = node_offset
            next_is_present = idx + 1 < len(entry_nodes)
            if node.kind == ROMFH_HRD:
                hdr_sz = _header_size(node.name)
                pos += hdr_sz
                layout.append((node, node_offset, 0, node.target_offset or 0, 0, b"",
                               prev_idx, next_is_present))
                prev_idx = len(layout) - 1
            elif node.kind == ROMFH_REG:
                hdr_sz = _header_size(node.name)
                data_padded = _pad16(node.data)
                pos += hdr_sz + len(data_padded)
                layout.append((node, node_offset, 0, 0, len(node.data), data_padded,
                               prev_idx, next_is_present))
                prev_idx = len(layout) - 1
            elif node.kind == ROMFH_SYM:
                hdr_sz = _header_size(node.name)
                data_padded = _pad16(node.data)
                pos += hdr_sz + len(data_padded)
                layout.append((node, node_offset, 0, 0, len(node.data), data_padded,
                               prev_idx, next_is_present))
                prev_idx = len(layout) - 1
            elif node.kind == ROMFH_DIR:
                if node.name == ".":
                    hdr_sz = _header_size(node.name)
                    pos += hdr_sz
                    layout.append((node, node_offset, 0, node.target_offset or node_offset,
                                   0, b"", prev_idx, next_is_present))
                    prev_idx = len(layout) - 1
                else:
                    idx_in_layout = len(layout)
                    layout.append((node, node_offset, 0, node_offset + _header_size(node.name),
                                   0, b"", prev_idx, next_is_present))
                    assign_dir(node, dir_offset, next_is_present, is_root=False)
                    prev_idx = idx_in_layout
            else:
                raise ValueError(f"unsupported ROMFS kind: {node.kind}")

        return first_child_offset

    assign_dir(root, pos, has_next_sibling=False, is_root=True)

    total_size = pos
    # Pad image to 1024-byte boundary so block reads always see full blocks cleanly.
    padded_total = (total_size + 1023) & ~1023
    buf = bytearray(padded_total)

    # Patch next-sibling offsets per directory (using linked prev_idx pointers).
    next_offset_by_idx: Dict[int, int] = {}
    for idx in range(len(layout)):
        prev_idx = layout[idx][6]
        if prev_idx is not None:
            next_offset_by_idx[prev_idx] = layout[idx][1]

    for idx, (node, node_offset, _, spec, size, data_padded, _, _) in enumerate(layout):
        next_off = next_offset_by_idx.get(idx, 0)
        flags = node.kind
        if node.kind == ROMFH_REG and (node.mode & 0o111):
            flags |= ROMFH_EXEC
        elif node.kind == ROMFH_DIR:
            flags |= ROMFH_EXEC
        nextfh = (next_off & ~15) | (flags & 15)
        _write_header(buf, node_offset, nextfh, spec, size, node.name)
        if data_padded:
            hdr_end = node_offset + _header_size(node.name)
            buf[hdr_end:hdr_end + len(data_padded)] = data_padded

    # Write superblock last; checksum covers first min(total_size, 512) bytes.
    sb_prefix = ROMFS_MAGIC + struct.pack(">II", total_size, 0) + vol_bytes
    buf[0:len(sb_prefix)] = sb_prefix
    cksum = _be32_checksum(bytes(buf[0:min(total_size, 512)]))
    struct.pack_into(">I", buf, 12, cksum)
    return bytes(buf)


def load_directory_tree(src_dir: Path) -> RomfsEntry:
    """Read a host directory tree into a deterministic RomfsEntry root."""
    if not src_dir.is_dir():
        raise ValueError(f"source directory does not exist: {src_dir}")

    def walk(path: Path) -> RomfsEntry:
        entry = RomfsEntry(name=path.name, kind=ROMFH_DIR, mode=0o755)
        for child in sorted(path.iterdir(), key=lambda p: p.name):
            if child.is_symlink():
                target = str(child.readlink()).encode("utf-8")
                entry.children[child.name] = RomfsEntry(
                    name=child.name, kind=ROMFH_SYM, mode=0o777, data=target
                )
            elif child.is_dir():
                entry.children[child.name] = walk(child)
            elif child.is_file():
                st = child.stat()
                entry.children[child.name] = RomfsEntry(
                    name=child.name, kind=ROMFH_REG, mode=st.st_mode & 0o777,
                    data=child.read_bytes()
                )
            else:
                raise ValueError(f"unsupported special file in ROMFS source: {child}")
        return entry

    return walk(src_dir)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="input directory tree")
    parser.add_argument("output", type=Path, help="output ROMFS image file")
    parser.add_argument("--volume", default="lavos-romfs", help="volume label")
    args = parser.parse_args(argv)
    tree = load_directory_tree(args.source)
    img = build_romfs_from_tree(tree, volume_name=args.volume)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(img)
    print(f"wrote {len(img)} bytes ROMFS image to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
