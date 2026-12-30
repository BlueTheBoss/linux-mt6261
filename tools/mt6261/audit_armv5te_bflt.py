#!/usr/bin/env python3
"""Conservatively audit executable ARM code in an ELF and matching bFLT.

This is a static emitted-code screen, not proof of ARM7EJ-S silicon behavior.
It disassembles only ELF executable ranges identified by ARM mapping symbols
($a/$t); $d ranges are excluded so literal pools and inline tables are not
treated as instructions. Unknown mappings, instructions, formats, or payload
mismatches fail closed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import sys

try:
    from capstone import (CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_LITTLE_ENDIAN,
                         CS_MODE_THUMB, Cs, __version__ as capstone_version)
except ImportError as exc:  # pragma: no cover - depends on host package
    raise SystemExit("audit_armv5te_bflt.py requires Python Capstone 5.x") from exc
if not capstone_version.startswith("5."):
    raise SystemExit(f"audit_armv5te_bflt.py requires Python Capstone 5.x, got {capstone_version}")

ELF_MAGIC = b"\x7fELF"
ET_EXEC = 2
ET_DYN = 3
EM_ARM = 40
SHT_PROGBITS = 1
SHT_SYMTAB = 2
SHT_STRTAB = 3
SHT_DYNSYM = 11
SHF_ALLOC = 0x2
SHF_EXECINSTR = 0x4
BFLT_HEADER_SIZE = 64

# ARMv5TE core/DSP instruction IDs. Anything Capstone decodes outside this
# deliberately explicit set is reported as unknown rather than accepted.
ALLOWED_NAMES = set("""
ADC ADD AND ASR B BIC BKPT BL BLX BX CLZ CMN CMP EOR LDM LDR LDRB
LDRBT LDRD LDRH LDRSB LDRSH LDRT LSL LSR LDMDA MLA MOV MRS MSR MUL MVN NOP ORR PLD
POP PUSH QADD QDADD QDSUB QSUB RSB RSC SMLABB SMLABT SMLATB SMLATT SMLAL
SMLALBB SMLALBT SMLALTB SMLALTT SMLAWB SMLAWT SMULBB SMULBT SMULTB SMULL
SMULTT SMULWB SMULWT SBC SVC STR STRB STRBT STRH STRT SUB SWI TEQ TST
UMULL UMLAL ROR RRX STM STMDB STMIA STMIB STRD LDMDB LDMIB
""".split())

# Instructions available only after ARMv5TE or incompatible with this target.
FORBIDDEN_NAMES = set("""
CBZ CBNZ CPS DMB DSB ISB LDREX LDREXB LDREXD LDREXH STREX STREXB STREXD
STREXH MOVW MOVT REV REV16 REVSH RBIT CLREX UDF UDIV SDIV UBFX SBFX BFI
BFC SADD8 SASX SSAX SSUB8 SADD16 SSUB16 SEL USAD8 USADA8 PKHBT PKHTB
SSAT USAT WFE WFI SEV YIELD RFE SRS MCR MRC CDP LDC STC LDC2 STC2 LDCL STCL
FLDMIAX FSTMIAX VLDMIA VSTMIA
""".split())


class AuditError(ValueError):
    pass


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def base_mnemonic(mnemonic: str) -> str:
    """Remove ARM condition/flag suffixes without collapsing MOVW/MOVT."""
    value = mnemonic.lower()
    if value in (n.lower() for n in ALLOWED_NAMES | FORBIDDEN_NAMES):
        return value.upper()
    for condition in ("eq", "ne", "cs", "hs", "cc", "lo", "mi", "pl",
                      "vs", "vc", "hi", "ls", "ge", "lt", "gt", "le", "al"):
        if value.endswith(condition):
            stem = value[:-len(condition)]
            if stem.upper() in ALLOWED_NAMES or stem.upper() in FORBIDDEN_NAMES:
                return stem.upper()
            if stem.endswith("s") and (stem[:-1].upper() in ALLOWED_NAMES or
                                        stem[:-1].upper() in FORBIDDEN_NAMES):
                return stem[:-1].upper()
    if value.endswith("s") and value[:-1].upper() in ALLOWED_NAMES:
        return value[:-1].upper()
    return value.upper()


BANKED_REGISTER = re.compile(
    r"\b(?:r(?:1[0-5]|[0-9])|sp|lr|pc|cpsr|spsr)_(?:hyp|mon|abt|und|irq|fiq|svc)\b",
    re.IGNORECASE)


def _bounds(data: bytes, offset: int, size: int, label: str) -> bytes:
    if offset < 0 or size < 0 or offset + size > len(data):
        raise AuditError(f"truncated/out-of-range {label}")
    return data[offset:offset + size]


def read_elf(data: bytes) -> dict:
    if len(data) < 52 or data[:4] != ELF_MAGIC:
        raise AuditError("input is not ELF")
    if data[4] != 1 or data[5] != 1 or data[6] != 1:
        raise AuditError("expected ELF32 little-endian version 1")
    (etype, machine, version, entry, phoff, shoff, flags, ehsize,
     phentsize, phnum, shentsize, shnum, shstrndx) = struct.unpack_from(
        "<HHIIIIIHHHHHH", data, 16)
    if etype not in (ET_EXEC, ET_DYN) or machine != EM_ARM or version != 1:
        raise AuditError("expected ARM ELF executable/shared object")
    if (flags & 0xFF000000) != 0x05000000:
        raise AuditError("expected ARM EABI v5 artifact")
    if flags & 0x400 or not (flags & 0x200):
        raise AuditError("expected soft-float ABI; hard-float or unspecified ABI refused")
    if ehsize != 52 or shentsize != 40 or not shnum or shstrndx >= shnum:
        raise AuditError("unsupported or incomplete ELF section table")
    _bounds(data, shoff, shnum * shentsize, "ELF section table")
    sections = []
    for i in range(shnum):
        (name, stype, sflags, addr, offset, size, link, info,
         align, entsize) = struct.unpack_from("<10I", data, shoff + i * shentsize)
        sections.append(dict(index=i, name_off=name, type=stype, flags=sflags,
                             addr=addr, offset=offset, size=size, link=link,
                             info=info, align=align, entsize=entsize))
    namesec = sections[shstrndx]
    names = _bounds(data, namesec["offset"], namesec["size"], "section names")
    for section in sections:
        no = section["name_off"]
        if no >= len(names):
            raise AuditError("invalid section-name offset")
        end = names.find(b"\0", no)
        if end < 0:
            raise AuditError("unterminated section name")
        section["name"] = names[no:end].decode("ascii", "strict")
    return dict(data=data, etype=etype, machine=machine, flags=flags,
                entry=entry, sections=sections)


def _symbols(elf: dict) -> list[dict]:
    data = elf["data"]
    symbols = []
    found_symtab = False
    for sec in elf["sections"]:
        if sec["type"] not in (SHT_SYMTAB, SHT_DYNSYM):
            continue
        found_symtab = True
        if sec["link"] >= len(elf["sections"]):
            raise AuditError("symbol table has invalid string-table link")
        strsec = elf["sections"][sec["link"]]
        strings = _bounds(data, strsec["offset"], strsec["size"], "symbol strings")
        entsize = sec["entsize"] or 16
        if entsize < 16 or sec["size"] % entsize:
            raise AuditError("unsupported symbol table entry size")
        raw = _bounds(data, sec["offset"], sec["size"], "symbol table")
        for off in range(0, len(raw), entsize):
            nameoff, value, size, info, other, shndx = struct.unpack_from(
                "<IIIBBH", raw, off)
            if nameoff >= len(strings):
                raise AuditError("invalid symbol-name offset")
            end = strings.find(b"\0", nameoff)
            if end < 0:
                raise AuditError("unterminated symbol name")
            name = strings[nameoff:end].decode("ascii", "replace")
            symbols.append(dict(name=name, value=value, size=size,
                                info=info, shndx=shndx))
    if not found_symtab:
        raise AuditError("ELF has no symbol table; ARM code/data mapping is unknown")
    return symbols


def _mapping_ranges(elf: dict, section: dict, symbols: list[dict]) -> list[tuple[int, int, str]]:
    markers = []
    for sym in symbols:
        if sym["shndx"] != section["index"]:
            continue
        name = sym["name"]
        if len(name) >= 2 and name[0] == "$" and name[1] in "adt" and (
                len(name) == 2 or name[2] == "."):
            markers.append((sym["value"], name[1]))
    markers.sort()
    if not markers or markers[0][0] != section["addr"]:
        raise AuditError(f"{section['name']}: missing mapping symbol at executable section start")
    # Multiple same-address map symbols are ambiguous unless their mode agrees.
    collapsed = []
    for address, kind in markers:
        if collapsed and collapsed[-1][0] == address:
            if collapsed[-1][1] != kind:
                raise AuditError(f"{section['name']}: conflicting mapping symbols at 0x{address:x}")
            continue
        collapsed.append((address, kind))
    out = []
    section_end = section["addr"] + section["size"]
    for i, (start, kind) in enumerate(collapsed):
        end = collapsed[i + 1][0] if i + 1 < len(collapsed) else section_end
        if start < section["addr"] or end > section_end or start >= end:
            raise AuditError(f"{section['name']}: invalid ARM mapping range")
        if kind != "d":
            out.append((start, end, kind))
    return out


def _decode(elf: dict, symbols: list[dict]) -> dict:
    data = elf["data"]
    instructions = []
    findings = []
    modes = set()
    for sec in elf["sections"]:
        if not (sec["flags"] & SHF_ALLOC and sec["flags"] & SHF_EXECINSTR and
                sec["type"] == SHT_PROGBITS and sec["size"]):
            continue
        _bounds(data, sec["offset"], sec["size"], f"{sec['name']} bytes")
        ranges = _mapping_ranges(elf, sec, symbols)
        for start, end, kind in ranges:
            mode = (CS_MODE_ARM if kind == "a" else CS_MODE_THUMB) | CS_MODE_LITTLE_ENDIAN
            decoder = Cs(CS_ARCH_ARM, mode)
            decoder.detail = False
            lo = sec["offset"] + start - sec["addr"]
            blob = data[lo:lo + end - start]
            if kind == "a" and len(blob) % 4:
                raise AuditError(f"{sec['name']} ARM range at 0x{start:x} is not word aligned")
            if kind == "t" and len(blob) % 2:
                raise AuditError(f"{sec['name']} Thumb range at 0x{start:x} is not halfword aligned")
            cursor = 0
            for insn in decoder.disasm(blob, start):
                if insn.address != start + cursor or not insn.size:
                    raise AuditError(f"undecodable {kind.upper()} bytes at 0x{start + cursor:x}")
                cursor += insn.size
                # Use rendered mnemonic for aliases such as MOVW: Capstone IDs
                # can intentionally alias a more general instruction family.
                name = base_mnemonic(insn.mnemonic)
                banked = BANKED_REGISTER.search(insn.op_str)
                if banked:
                    findings.append(dict(kind="unsupported", address=insn.address,
                                         mode=kind.upper(), mnemonic=insn.mnemonic,
                                         decoded_base=name,
                                         reason=f"unsupported banked-register operand {banked.group(0)}"))
                elif kind == "t" and insn.size == 4 and name not in ("BL", "BLX"):
                    findings.append(dict(kind="unsupported", address=insn.address,
                                         mode=kind.upper(), mnemonic=insn.mnemonic,
                                         decoded_base=name,
                                         reason="non-branch 32-bit Thumb encoding is outside ARMv5 Thumb-1"))
                elif name in FORBIDDEN_NAMES:
                    findings.append(dict(kind="unsupported", address=insn.address,
                                         mode=kind.upper(), mnemonic=insn.mnemonic,
                                         decoded_base=name))
                elif name not in ALLOWED_NAMES:
                    findings.append(dict(kind="unknown", address=insn.address,
                                         mode=kind.upper(), mnemonic=insn.mnemonic,
                                         decoded_base=name or f"capstone-{insn.id}"))
                instructions.append(dict(address=insn.address, mode=kind.upper(),
                                         mnemonic=insn.mnemonic, operands=insn.op_str,
                                         bytes=insn.bytes.hex()))
                modes.add(kind.upper())
            if cursor != len(blob):
                raise AuditError(f"undecodable tail at 0x{start + cursor:x}")
    if not instructions:
        raise AuditError("no mapped executable instructions found")
    counts = {}
    for item in instructions:
        counts[item["mnemonic"]] = counts.get(item["mnemonic"], 0) + 1
    return dict(instruction_count=len(instructions), modes=sorted(modes),
                instruction_counts=dict(sorted(counts.items())),
                instructions=instructions, findings=findings)


def _bflt_pair(elf: dict, bflt_data: bytes) -> dict:
    if len(bflt_data) < BFLT_HEADER_SIZE or bflt_data[:4] != b"bFLT":
        raise AuditError("paired artifact is not bFLT")
    fields = struct.unpack_from(">4s15I", bflt_data, 0)
    _, rev, entry, data_start, data_end, bss_end, stack, reloc_start, reloc_count, flags, *_ = fields
    if rev != 4 or data_start < BFLT_HEADER_SIZE or data_start > data_end or data_end > len(bflt_data):
        raise AuditError("unsupported or invalid bFLT layout")
    from elf2bflt import convert_elf_to_bflt
    expected = convert_elf_to_bflt(elf["data"], stack_size=stack,
                                   xip=not bool(flags & 1), gotpic=bool(flags & 2))
    if expected != bflt_data:
        raise AuditError("bFLT does not exactly match ELF conversion (including relocation-adjusted text)")
    actual = bflt_data[BFLT_HEADER_SIZE:data_start]
    return dict(revision=rev, flags=flags, entry=entry, data_start=data_start,
                text_bytes=len(actual), text_sha256=sha256(actual),
                stack_bytes=stack, reloc_count=reloc_count,
                reloc_start=reloc_start, data_end=data_end, bss_end=bss_end)


def audit(elf_path: Path, bflt_path: Path | None = None) -> dict:
    elf_data = elf_path.read_bytes()
    elf = read_elf(elf_data)
    symbols = _symbols(elf)
    decoded = _decode(elf, symbols)
    report = dict(schema="lavos-armv5te-emitted-code-audit-v1",
                  audit_scope="mapped executable ELF sections only; static screen, not silicon proof",
                  elf=dict(path=str(elf_path), bytes=len(elf_data), sha256=sha256(elf_data),
                           entry=elf["entry"], flags=elf["flags"]),
                  code=decoded, passed=not decoded["findings"])
    if bflt_path:
        binary = bflt_path.read_bytes()
        report["bflt"] = dict(path=str(bflt_path), bytes=len(binary), sha256=sha256(binary),
                              matched_text=_bflt_pair(elf, binary))
    return report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("elf", type=Path, help="linked ARM ELF with mapping symbols")
    parser.add_argument("--bflt", type=Path, help="require exact matching bFLT text payload")
    parser.add_argument("--json", type=Path, help="write full JSON report")
    args = parser.parse_args(argv)
    try:
        report = audit(args.elf, args.bflt)
    except (OSError, UnicodeError, struct.error, AuditError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(rendered, encoding="utf-8")
    print(json.dumps({"passed": report["passed"], "elf_sha256": report["elf"]["sha256"],
                      "bflt_sha256": report.get("bflt", {}).get("sha256"),
                      "instruction_count": report["code"]["instruction_count"],
                      "modes": report["code"]["modes"],
                      "distinct_mnemonics": len(report["code"]["instruction_counts"]),
                      "findings": report["code"]["findings"],
                      "report": str(args.json) if args.json else None}, sort_keys=True))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
