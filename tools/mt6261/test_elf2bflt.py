#!/usr/bin/env python3
"""Unit tests for pure-Python ARM ELF32-LE to bFLT v4 converter."""

from pathlib import Path
import struct
import subprocess
import tempfile
import unittest

import audit_bflt
import elf2bflt

ROOT = Path(__file__).resolve().parents[2]


class Elf2BfltTest(unittest.TestCase):
    def test_converts_real_arm_elf_with_abs32_reloc(self):
        src = (
            ".syntax unified\n"
            ".arm\n"
            ".section .text._start, \"ax\"\n"
            ".global _start\n"
            "_start:\n"
            "    ldr r0, ptr_msg\n"
            "    bx lr\n"
            "ptr_msg:\n"
            "    .word msg\n"
            ".section .data\n"
            "msg:\n"
            "    .asciz \"lavos\"\n"
            ".section .bss\n"
            "buf:\n"
            "    .space 64\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            s_path = Path(tmp) / "t.S"
            o_path = Path(tmp) / "t.o"
            e_path = Path(tmp) / "t.elf"
            b_path = Path(tmp) / "t.bflt"
            s_path.write_text(src, encoding="utf-8")
            subprocess.run(["arm-none-eabi-as", "-march=armv5te", "-o", o_path, s_path], check=True)
            subprocess.run(
                ["arm-none-eabi-ld", "-q", "-T", str(ROOT / "tools/mt6261/bflt.ld"),
                 "-o", e_path, o_path],
                check=True,
            )
            out = elf2bflt.convert_elf_to_bflt(e_path.read_bytes(), stack_size=4096)
            b_path.write_bytes(out)
            report = audit_bflt.audit_bflt(b_path, min_stack_bytes=4096)
            self.assertTrue(report["passed"], report)
            self.assertEqual(report["reloc_count"], 1)
            self.assertEqual(report["bss_size"], 64)
            # First relocation must point to ptr_msg (offset 8 from text start).
            (reloc0,) = struct.unpack_from(">I", out, report["reloc_start"])
            self.assertEqual(reloc0, 8)

    def test_rejects_non_elf(self):
        with self.assertRaises(ValueError):
            elf2bflt.convert_elf_to_bflt(b"not-an-elf")


if __name__ == "__main__":
    unittest.main()
