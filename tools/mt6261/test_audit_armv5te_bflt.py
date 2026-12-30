#!/usr/bin/env python3
"""Host fixtures for mapped ARM executable-code auditing."""

import struct
import tempfile
import unittest
from pathlib import Path

import audit_armv5te_bflt as audit


def elf_fixture(code: bytes, mappings: list[tuple[int, str]]) -> bytes:
    """Build the small ELF32 ARM executable subset used by these fixtures."""
    names = b"\0.text\0.symtab\0.strtab\0.shstrtab\0"
    name_offsets = {".text": 1, ".symtab": 7, ".strtab": 15, ".shstrtab": 23}
    strings = b"\0$a\0$d\0$t\0"
    string_offsets = {"$a": 1, "$d": 4, "$t": 7}
    symbols = [bytes(16)]
    for value, mode in mappings:
        symbols.append(struct.pack("<IIIBBH", string_offsets["$" + mode],
                                   value, 0, 0, 0, 1))
    symtab = b"".join(symbols)
    off_text = 0x100
    off_sym = (off_text + len(code) + 3) & ~3
    off_str = off_sym + len(symtab)
    off_names = off_str + len(strings)
    off_sh = (off_names + len(names) + 3) & ~3
    blob = bytearray(off_sh + 5 * 40)
    blob[off_text:off_text + len(code)] = code
    blob[off_sym:off_sym + len(symtab)] = symtab
    blob[off_str:off_str + len(strings)] = strings
    blob[off_names:off_names + len(names)] = names
    ident = b"\x7fELF\x01\x01\x01" + bytes(9)
    struct.pack_into("<16sHHIIIIIHHHHHH", blob, 0, ident, 2, 40, 1, 0, 0,
                     off_sh, 0x05000200, 52, 0, 0, 40, 5, 4)
    sh = [bytes(40)]
    sh.append(struct.pack("<10I", name_offsets[".text"], 1, 0x6, 0,
                          off_text, len(code), 0, 0, 4, 0))
    sh.append(struct.pack("<10I", name_offsets[".symtab"], 2, 0, 0,
                          off_sym, len(symtab), 3, 1, 4, 16))
    sh.append(struct.pack("<10I", name_offsets[".strtab"], 3, 0, 0,
                          off_str, len(strings), 0, 0, 1, 0))
    sh.append(struct.pack("<10I", name_offsets[".shstrtab"], 3, 0, 0,
                          off_names, len(names), 0, 0, 1, 0))
    blob[off_sh:] = b"".join(sh)
    return bytes(blob)


def bflt_fixture(text: bytes) -> bytes:
    start = audit.BFLT_HEADER_SIZE + len(text)
    header = struct.pack(">4s15I", b"bFLT", 4, 64, start, start, start,
                         2048, start, 0, 1, 0, 0, 0, 0, 0, 0)
    return header + text


class ArmV5TEAuditTests(unittest.TestCase):
    def test_literal_data_is_skipped_and_matching_bflt_passes(self):
        # mov r0,r0 followed by a literal whose bits decode as post-v5 MOVW.
        code = bytes.fromhex("0000a0e1 010000e3")
        elf = elf_fixture(code, [(0, "a"), (4, "d")])
        with tempfile.TemporaryDirectory() as td:
            ep = Path(td) / "app.elf"
            bp = Path(td) / "app.bflt"
            ep.write_bytes(elf)
            bp.write_bytes(bflt_fixture(code))
            report = audit.audit(ep, bp)
        self.assertTrue(report["passed"])
        self.assertEqual(report["code"]["instruction_count"], 1)
        self.assertEqual(report["code"]["findings"], [])
        self.assertEqual(report["bflt"]["matched_text"]["text_bytes"], len(code))

    def test_unsupported_instruction_is_reported(self):
        elf = elf_fixture(bytes.fromhex("010000e3"), [(0, "a")])
        with tempfile.TemporaryDirectory() as td:
            ep = Path(td) / "app.elf"
            ep.write_bytes(elf)
            report = audit.audit(ep)
        self.assertFalse(report["passed"])
        self.assertEqual(report["code"]["findings"][0]["mnemonic"], "movw")

    def test_missing_mapping_symbol_fails_closed(self):
        elf = elf_fixture(bytes.fromhex("0000a0e1"), [(0, "d")])
        with tempfile.TemporaryDirectory() as td:
            ep = Path(td) / "app.elf"
            ep.write_bytes(elf)
            with self.assertRaisesRegex(audit.AuditError, "no mapped executable"):
                audit.audit(ep)

    def test_bflt_text_mismatch_fails_closed(self):
        code = bytes.fromhex("0000a0e1")
        elf = elf_fixture(code, [(0, "a")])
        with tempfile.TemporaryDirectory() as td:
            ep = Path(td) / "app.elf"
            bp = Path(td) / "app.bflt"
            ep.write_bytes(elf)
            bp.write_bytes(bflt_fixture(bytes.fromhex("010000e1")))
            with self.assertRaisesRegex(audit.AuditError, "does not exactly match"):
                audit.audit(ep, bp)

    def test_banked_mode_register_operand_is_rejected(self):
        self.assertIsNotNone(audit.BANKED_REGISTER.search("SP_hyp, lr"))
        self.assertIsNotNone(audit.BANKED_REGISTER.search("r13_mon"))
        self.assertIsNone(audit.BANKED_REGISTER.search("cpsr_f"))


if __name__ == "__main__":
    unittest.main()
