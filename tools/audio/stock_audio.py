#!/usr/bin/env python3
"""Metadata-only XIP/Thumb xref scan for authorized MT6261 dumps.

Outputs addresses, call relationships, and literal-pool target values only;
never prints instruction bytes, disassembly text, strings, or file contents.
"""
from __future__ import annotations
import argparse
import hashlib
import struct
from pathlib import Path

DEFAULT_ENTRIES = (0x10033D88, 0x1005B8A0, 0x10030780, 0x100465CC)
# Pinned docs/reports/re2-artifacts/dsp/REPORT.md:138-218, 243-246.
# (selector, bank, trailer pointer, stored without descriptor indirection).
TABLES = (
    (255, 4, 0x1006AC50, True), (24, 4, 0x1006AB74, True),
    (5, 4, 0x10069794, False), (7, 4, 0x1006E620, False),
    (25, 4, 0x1006ADEC, False), (6001, 4, 0x10072AE8, False),
    (6002, 4, 0x10077184, False), (6003, 4, 0x10078FFC, False),
    (5, 6, 0x10079424, False), (5, 3, 0x1007A14C, False),
    (7, 3, 0x1007AC40, False), (30, 3, 0x1007C4FC, False),
    (6001, 3, 0x1007B590, False), (6002, 3, 0x1007BE78, False),
    (6003, 3, 0x1007C498, False),
)


def descriptor(data, base, address, stored):
    """Return metadata only. Never assume the table itself is a payload."""
    offset = address - base
    if not 0 <= offset <= len(data) - 12:
        raise ValueError("descriptor outside image")
    first, start, size = struct.unpack_from("<III", data, offset)
    if stored:
        dest, decoded = first, size
    else:
        if first != address - 12 or offset < 12:
            raise ValueError("invalid descriptor backlink")
        dest, _, decoded = struct.unpack_from("<III", data, offset - 12)
    begin = start - base
    if not (size and decoded and 0 <= begin < begin + size <= offset - (0 if stored else 12)):
        raise ValueError("invalid input span")
    return begin, size, decoded, dest, sha256(data[begin:begin + size])


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def scan_thumb(data: bytes, xip_base: int, entry: int, span: int) -> list[tuple[str, int, int]]:
    from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
    from capstone.arm import ARM_OP_IMM, ARM_OP_MEM, ARM_REG_PC
    start = entry - xip_base
    if start < 0 or start >= len(data):
        raise ValueError(f"entry 0x{entry:08X} is outside image")
    end = min(len(data), start + span)
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    md.detail = True
    out = []
    for insn in md.disasm(data[start:end], entry):
        pc = insn.address & ~1
        if insn.mnemonic in ("bl", "blx"):
            for operand in insn.operands:
                if operand.type == ARM_OP_IMM:
                    out.append(("CALL", pc, operand.imm & ~1))
                    break
        if insn.mnemonic == "ldr":
            for operand in insn.operands:
                if operand.type == ARM_OP_MEM and operand.mem.base == ARM_REG_PC:
                    slot = ((pc + 4) & ~3) + operand.mem.disp
                    off = slot - xip_base
                    if 0 <= off <= len(data) - 4:
                        value = struct.unpack_from("<I", data, off)[0]
                        out.append(("LITERAL", pc, value))
                    break
    return out


def selector_words(data):
    """Execute only the five register operations before the stock STRH."""
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB
    from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R5, UC_ARM_REG_PC
    if sha256(data) != "104b56708d6a5706304b5d0ec796b6853650c877a052a9568287847d1e589c7e":
        raise ValueError("loader check requires the documented stock image")
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    cpu.mem_map(0x1000, 4096)
    cpu.mem_write(0x1000, data[0x5b8cc:0x5b8d6])
    for selector in (0, 5, 7, 24, 25, 6001):
        cpu.reg_write(UC_ARM_REG_R5, selector)
        cpu.emu_start(0x1001, 0x100a, count=5)
        if cpu.reg_read(UC_ARM_REG_PC) != 0x100a:
            raise ValueError("incomplete stock calculation")
        value = cpu.reg_read(UC_ARM_REG_R0) & 0xffff
        legacy = 0x8000 | (1 << (selector & 15))
        yield selector, value, legacy


def check_loader(data):
    for selector, value, legacy in selector_words(data):
        print(f"SELECTOR id={selector} stock={value:#06x} legacy={legacy:#06x}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-loader", action="store_true")
    parser.add_argument("image", type=Path)
    parser.add_argument("--xip-base", type=lambda x: int(x, 0), default=0x10000000)
    parser.add_argument("--entry", action="append", type=lambda x: int(x, 0),
                        help="Thumb function VA; repeatable (default: four known loader/audio entries)")
    parser.add_argument("--span", type=lambda x: int(x, 0), default=0x100)
    args = parser.parse_args()
    if not 0 < args.span <= 0x10000:
        parser.error("span must be 1..65536")
    data = args.image.read_bytes()
    if args.check_loader:
        check_loader(data)
    print(f"IMAGE size={len(data)} path={args.image}")
    for selector, bank, address, stored in TABLES:
        try:
            off, size, decoded, dest, digest = descriptor(data, args.xip_base, address, stored)
        except ValueError as exc:
            print(f"UNRESOLVED table={address:#x} reason={exc}")
            continue
        print(f"TABLE selector={selector} bank={bank} table={address:#x} "
              f"offset={off:#x} input={size} declared={decoded} "
              f"dest_word={dest:#x} input_sha256={digest}")
    for entry in args.entry or DEFAULT_ENTRIES:
        print(f"ENTRY va=0x{entry:08X} xip_offset=0x{entry - args.xip_base:08X} span=0x{args.span:X}")
        for kind, pc, target in scan_thumb(data, args.xip_base, entry, args.span):
            print(f"{kind} pc=0x{pc:08X} target=0x{target:08X}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
