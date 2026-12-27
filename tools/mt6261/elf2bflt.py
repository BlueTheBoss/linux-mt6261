#!/usr/bin/env python3
"""Convert a linked ARM ELF32-LE (--emit-relocs) image into Linux bFLT v4.

Emits big-endian 64-byte header (magic='bFLT', rev=4, flags=BFLT_FLAG_RAM)
followed by flat text, data, and big-endian 32-bit absolute relocation offsets
matching fs/binfmt_flat.c. Zero external dependencies beyond Python stdlib.
"""

import argparse
from pathlib import Path
import struct
import sys

BFLT_HEADER_SIZE = 64
BFLT_FLAG_RAM = 0x01
BFLT_FLAG_GOTPIC = 0x02

EI_CLASS = 4
ELFCLASS32 = 1
EI_DATA = 5
ELFDATA2LSB = 1
EM_ARM = 40
SHT_PROGBITS = 1
SHT_NOBITS = 8
SHT_REL = 9
SHF_ALLOC = 0x2
R_ARM_ABS32 = 2
R_ARM_TARGET1 = 38


def convert_elf_to_bflt(elf_bytes: bytes, stack_size: int = 8192,
                        xip: bool = False, gotpic: bool = False) -> bytes:
    if len(elf_bytes) < 52 or elf_bytes[:4] != b"\x7fELF":
        raise ValueError("input is not an ELF binary")
    if elf_bytes[EI_CLASS] != ELFCLASS32 or elf_bytes[EI_DATA] != ELFDATA2LSB:
        raise ValueError("expected ELF32 little-endian input")

    (
        _e_type,
        e_machine,
        _e_version,
        e_entry,
        _e_phoff,
        e_shoff,
        _e_flags,
        _e_ehsize,
        _e_phentsize,
        _e_phnum,
        e_shentsize,
        e_shnum,
        e_shstrndx,
    ) = struct.unpack_from("<HHIIIIIHHHHHH", elf_bytes, 16)
    if e_machine != EM_ARM:
        raise ValueError(f"expected EM_ARM (40), got {e_machine}")

    sections = []
    for i in range(e_shnum):
        off = e_shoff + i * e_shentsize
        sh = struct.unpack_from("<10I", elf_bytes, off)
        sections.append({
            "index": i,
            "name_off": sh[0],
            "type": sh[1],
            "flags": sh[2],
            "addr": sh[3],
            "offset": sh[4],
            "size": sh[5],
            "link": sh[6],
            "info": sh[7],
            "align": sh[8],
            "entsize": sh[9],
        })

    strtab_sec = sections[e_shstrndx]
    strtab = elf_bytes[strtab_sec["offset"]:strtab_sec["offset"] + strtab_sec["size"]]

    def sec_name(sec):
        end = strtab.index(b"\x00", sec["name_off"])
        return strtab[sec["name_off"]:end].decode("ascii", errors="replace")

    for sec in sections:
        sec["name"] = sec_name(sec)

    # Identify contiguous .text (RX/R), .data (RW PROGBITS), .bss (RW NOBITS).
    text_secs = [s for s in sections if (s["flags"] & SHF_ALLOC) and s["type"] == SHT_PROGBITS and s["size"] > 0 and (s["name"].startswith((".text", ".rodata", ".ARM.extab")) or s["name"] in (".init", ".fini"))]
    data_secs = [s for s in sections if (s["flags"] & SHF_ALLOC) and s["type"] == SHT_PROGBITS and s["size"] > 0 and s not in text_secs]
    bss_secs = [s for s in sections if (s["flags"] & SHF_ALLOC) and s["type"] == SHT_NOBITS and s["size"] > 0]

    if not text_secs:
        raise ValueError("no allocatable .text section found in ELF")
    got_secs = [s for s in sections if s["type"] == SHT_PROGBITS and
                s["name"] in (".got", ".got.plt") and s["size"] > 0]
    if gotpic and not got_secs:
        raise ValueError("GOTPIC conversion requires a nonempty .got section")

    base_addr = min(s["addr"] for s in text_secs)
    text_end_addr = max(s["addr"] + s["size"] for s in text_secs)
    # Align data_start to 4 bytes.
    data_start_addr = (text_end_addr + 3) & ~3
    if gotpic and min(s["addr"] for s in got_secs) != data_start_addr:
        raise ValueError("GOTPIC .got must begin the bFLT data segment")
    if data_secs:
        first_data = min(s["addr"] for s in data_secs)
        if first_data < data_start_addr:
            raise ValueError("data section overlaps text section")
        data_end_addr = max(s["addr"] + s["size"] for s in data_secs)
        data_end_addr = (data_end_addr + 3) & ~3
    else:
        data_end_addr = data_start_addr

    if bss_secs:
        bss_end_addr = max(s["addr"] + s["size"] for s in bss_secs)
        bss_end_addr = (bss_end_addr + 3) & ~3
    else:
        bss_end_addr = data_end_addr

    if bss_end_addr < data_end_addr:
        bss_end_addr = data_end_addr

    image_size = data_end_addr - base_addr
    flat_img = bytearray(image_size)
    alloc_indices = set()
    for sec in text_secs + data_secs:
        rel_off = sec["addr"] - base_addr
        flat_img[rel_off:rel_off + sec["size"]] = elf_bytes[sec["offset"]:sec["offset"] + sec["size"]]
        alloc_indices.add(sec["index"])

    got_ranges = [(s["addr"] - base_addr, s["addr"] - base_addr + s["size"])
                  for s in got_secs]

    # NOMMU GOTPIC stores its GOT at the start of data and lets binfmt_flat
    # relocate each pointer slot until the -1 sentinel. The GOT words must be
    # image-relative little-endian offsets for this kernel's GOTPIC path.
    if gotpic:
        for got_start, got_end in got_ranges:
            if got_start < data_start_addr - base_addr or got_end > data_end_addr - base_addr:
                raise ValueError("GOTPIC .got is outside the initialized data segment")
            if got_end - got_start < 4 or (got_end - got_start) % 4:
                raise ValueError("GOTPIC .got must contain aligned 32-bit entries")
            sentinel_found = False
            for target_off in range(got_start, got_end, 4):
                (value,) = struct.unpack_from("<I", flat_img, target_off)
                if value == 0xffffffff:
                    sentinel_found = True
                    if target_off + 4 != got_end:
                        raise ValueError("GOTPIC GOT sentinel must be the final word")
                    break
                if value and base_addr <= value < bss_end_addr:
                    struct.pack_into("<I", flat_img, target_off, value - base_addr)
                elif value:
                    raise ValueError("GOTPIC GOT entry points outside this bFLT image")
            if not sentinel_found:
                raise ValueError("GOTPIC .got is missing its final 0xffffffff sentinel")

    # Collect absolute 32-bit relocations targeting allocatable PROGBITS sections.
    relocs = set()
    for sec in sections:
        if sec["type"] != SHT_REL or sec["info"] not in alloc_indices:
            continue
        for pos in range(sec["offset"], sec["offset"] + sec["size"], 8):
            r_offset, r_info = struct.unpack_from("<II", elf_bytes, pos)
            r_type = r_info & 0xFF
            if r_type in (R_ARM_ABS32, R_ARM_TARGET1):
                if r_offset < base_addr or r_offset + 4 > data_end_addr:
                    continue
                target_off = r_offset - base_addr
                if gotpic and target_off < text_end_addr - base_addr:
                    (text_value,) = struct.unpack_from("<I", flat_img, target_off)
                    if text_value == 0 or base_addr <= text_value < text_end_addr:
                        # Fixed NOR placement makes absolute references to
                        # immutable text safe. Writable targets still must go
                        # through the r10 based GOT and are rejected below.
                        continue
                    raise ValueError("GOTPIC executable relocation at 0x%x points to 0x%x "
                                     "outside immutable text [0x%x,0x%x)" %
                                     (r_offset, text_value, base_addr, text_end_addr))
                if gotpic and any(start <= target_off < end for start, end in got_ranges):
                    continue
                # Skip relocations pointing outside [base_addr, bss_end_addr) (e.g., weak undefined 0).
                (val,) = struct.unpack_from("<I", flat_img, target_off)
                if base_addr <= val < bss_end_addr:
                    if gotpic:
                        struct.pack_into("<I", flat_img, target_off, val - base_addr)
                    else:
                        # binfmt_flat.c calls ntohl() on the slot value when
                        # FLAT_FLAG_GOTPIC is not set.
                        struct.pack_into(">I", flat_img, target_off, val - base_addr)
                    relocs.add(target_off)

    # Static ld -q may leave resolved .got/.got.plt pointer slots without SHT_REL entries.
    # Relocate any non-zero word inside .got/.got.plt pointing into [base_addr, bss_end_addr).
    for sec in sections:
        if gotpic:
            continue
        if sec["name"] in (".got", ".got.plt") and sec["type"] == SHT_PROGBITS:
            for off in range(0, sec["size"], 4):
                target_off = (sec["addr"] + off) - base_addr
                if target_off in relocs or target_off < 0 or target_off + 4 > len(flat_img):
                    continue
                (val,) = struct.unpack_from("<I", flat_img, target_off)
                if val != 0 and base_addr <= val < bss_end_addr:
                    struct.pack_into(">I", flat_img, target_off, val - base_addr)
                    relocs.add(target_off)

    sorted_relocs = sorted(relocs)
    entry_off = BFLT_HEADER_SIZE + (e_entry - base_addr)
    data_start = BFLT_HEADER_SIZE + (data_start_addr - base_addr)
    data_end = BFLT_HEADER_SIZE + (data_end_addr - base_addr)
    bss_end = BFLT_HEADER_SIZE + (bss_end_addr - base_addr)
    reloc_start = data_end

    header = struct.pack(
        ">4s15I",
        b"bFLT",
        4,
        entry_off,
        data_start,
        data_end,
        bss_end,
        stack_size,
        reloc_start,
        len(sorted_relocs),
        (0 if xip else BFLT_FLAG_RAM) | (BFLT_FLAG_GOTPIC if gotpic else 0),
        0, 0, 0, 0, 0, 0,
    )
    reloc_bytes = b"".join(struct.pack(">I", off) for off in sorted_relocs)
    return header + bytes(flat_img) + reloc_bytes


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("elf", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--stack-size", type=int, default=8192)
    parser.add_argument("--xip", action="store_true",
                        help="clear FLAT_FLAG_RAM for ROM/NOR Execute-In-Place (OPT-05)")
    parser.add_argument("--gotpic", action="store_true",
                        help="emit NOMMU bFLT GOTPIC data layout for an ARM single-PIC-base r10 image")
    args = parser.parse_args(argv)
    bflt = convert_elf_to_bflt(args.elf.read_bytes(), stack_size=args.stack_size,
                               xip=args.xip, gotpic=args.gotpic)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(bflt)
    args.output.chmod(0o755)
    print(f"wrote {len(bflt)} bytes bFLT v4 to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
