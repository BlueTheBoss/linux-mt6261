#!/usr/bin/env python3
"""List ARM/Thumb PC-relative literal loads of candidate MMIO addresses.

This is a bounded reverse-engineering aid, not a disassembler/function
recovery system. It deliberately requires a caller-selected code range and an
explicit file-offset-to-VA mapping. A result proves only that an instruction
loads an MMIO-range integer from a literal pool; it does not prove the value is
dereferenced or identify the peripheral semantics.
"""

import argparse
import json
import struct
import sys

try:
    from capstone import (Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB,
                          CS_MODE_LITTLE_ENDIAN, CS_OPT_DETAIL)
    from capstone.arm import ARM_INS_LDR, ARM_OP_MEM, ARM_REG_PC
except ImportError as exc:  # pragma: no cover - environment diagnostic
    raise SystemExit("Capstone Python bindings are required: %s" % exc)


def _mapped_offset(address, map_va, map_offset, length, image_length):
    if address < map_va:
        return None
    offset = map_offset + address - map_va
    if offset < 0 or offset + length > image_length:
        return None
    return offset


def scan_bytes(data, map_va, map_offset, code_va, code_size, mode,
               mmio_start, mmio_end):
    """Return candidate PC-relative literal loads in one mapped code range."""
    if mode not in ("arm", "thumb"):
        raise ValueError("mode must be 'arm' or 'thumb'")
    if mmio_start >= mmio_end:
        raise ValueError("MMIO range must be non-empty and half-open")
    code_offset = _mapped_offset(code_va, map_va, map_offset, code_size, len(data))
    if code_offset is None:
        raise ValueError("selected code range is outside the supplied file mapping")
    alignment = 4 if mode == "arm" else 2
    if code_va % alignment or code_size % alignment:
        raise ValueError("code range is not aligned for %s state" % mode)

    cs_mode = (CS_MODE_ARM if mode == "arm" else CS_MODE_THUMB) | CS_MODE_LITTLE_ENDIAN
    md = Cs(CS_ARCH_ARM, cs_mode)
    md.detail = True
    found = []
    code = data[code_offset:code_offset + code_size]
    for insn in md.disasm(code, code_va):
        if insn.id != ARM_INS_LDR or len(insn.operands) < 2:
            continue
        mem = insn.operands[1]
        if mem.type != ARM_OP_MEM or mem.mem.base != ARM_REG_PC or mem.mem.index:
            continue
        # ARM reads PC as instruction+8; Thumb literal LDR aligns instruction+4.
        pc = insn.address + 8 if mode == "arm" else ((insn.address + 4) & ~3)
        literal_va = pc + mem.mem.disp
        literal_offset = _mapped_offset(literal_va, map_va, map_offset, 4, len(data))
        if literal_offset is None:
            continue
        value = struct.unpack_from("<I", data, literal_offset)[0]
        if mmio_start <= value < mmio_end:
            found.append({
                "instruction_va": insn.address,
                "instruction_bytes": bytes(insn.bytes).hex(),
                "instruction": insn.mnemonic + (" " + insn.op_str if insn.op_str else ""),
                "destination_register": insn.reg_name(insn.operands[0].reg),
                "literal_va": literal_va,
                "literal_file_offset": literal_offset,
                "value": value,
            })
    return found


def _number(value):
    return int(value, 0)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", help="input firmware image (read-only)")
    parser.add_argument("--map-va", required=True, type=_number,
                        help="VA corresponding to --map-offset")
    parser.add_argument("--map-offset", type=_number, default=0,
                        help="file offset corresponding to --map-va (default: 0)")
    parser.add_argument("--code-va", required=True, type=_number)
    parser.add_argument("--code-size", required=True, type=_number)
    parser.add_argument("--mode", required=True, choices=("arm", "thumb"))
    parser.add_argument("--mmio-start", type=_number, default=0xA0000000)
    parser.add_argument("--mmio-end", type=_number, default=0xA1000000,
                        help="exclusive end of candidate MMIO range")
    parser.add_argument("--json", action="store_true", help="emit JSON")
    args = parser.parse_args(argv)

    try:
        with open(args.image, "rb") as source:
            data = source.read()
        results = scan_bytes(data, args.map_va, args.map_offset,
                             args.code_va, args.code_size, args.mode,
                             args.mmio_start, args.mmio_end)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    if args.json:
        print(json.dumps({
            "image": args.image,
            "mapping": {"file_offset": args.map_offset, "va": args.map_va},
            "code": {"va": args.code_va, "size": args.code_size,
                     "mode": args.mode},
            "candidate_mmio_range": [args.mmio_start, args.mmio_end],
            "interpretation_limit": "literal load only; dereference/semantics unproven",
            "references": results,
        }, indent=2, sort_keys=True))
    else:
        for row in results:
            print("0x%08x: %-24s %s <- [0x%08x] = 0x%08x (file+0x%x)" % (
                row["instruction_va"], row["instruction"],
                row["destination_register"], row["literal_va"],
                row["value"], row["literal_file_offset"]))
        print("%d candidate literal load(s); dereference and semantics unproven" % len(results))
    return 0


if __name__ == "__main__":
    sys.exit(main())
