"""Strict ARM execution checks for stock DSP selector arithmetic.

Stock-code cases run only when MT6261_STOCK_DUMP names the locally authorized,
hash-pinned image. The test reads bounded instruction windows and emits no image
content.
"""
from __future__ import annotations

import os
import struct
from pathlib import Path
import sys
import unittest


ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from lavemu.cpu import ArmCpu
from tools.audio.dsp_selector import legacy_word, stock_word
from tools.audio.stock_audio import selector_words
from lavemu.memory import AddressSpace, Region
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_SP, UC_ARM_REG_PC
from tools.audio.dsp_load import LoadValidationError, required_segments, validate_load


DUMP_ENV = "MT6261_STOCK_DUMP"
SELECTOR_START = 0x1005B8CC
SELECTOR_END = 0x1005B8D6
SELECTOR_RELOC = 0x1000
SELECTORS = (0, 5, 7, 24, 25, 6001, 1, 15, 16, 31, 32, 255, 256, 257,
             0x10000, 0xFFFFFFFF)


def _stock_image(testcase: unittest.TestCase) -> tuple[bytes, dict[int, tuple[int, int]]] | None:
    name = os.environ.get(DUMP_ENV)
    if not name:
        testcase.skipTest(f"set {DUMP_ENV} to run hash-pinned stock-code checks")
    path = Path(name)
    try:
        info = path.stat()
    except OSError as exc:
        testcase.fail(f"cannot stat configured stock image: {exc}")
    testcase.assertEqual(info.st_size, 4 * 1024 * 1024,
                         "stock image must have the documented 4 MiB size")
    try:
        data = path.read_bytes()
    except OSError as exc:
        testcase.fail(f"cannot read configured stock image: {exc}")
    # selector_words enforces the documented whole-image SHA-256 before it
    # executes its five-instruction Thumb window. Consume only scalar results.
    try:
        results = {selector: (value, legacy)
                   for selector, value, legacy in selector_words(data)}
    except (ValueError, OSError) as exc:
        testcase.fail(f"stock image failed its pinned loader check: {exc}")
    return data, results


class DspSelectorContractTests(unittest.TestCase):
    def test_stock_thumb_window_matches_selector_models_in_strict_cpu(self):
        checked = _stock_image(self)
        image, stock_results = checked
        code_offset = SELECTOR_START - 0x10000000
        code = image[code_offset:code_offset + (SELECTOR_END - SELECTOR_START)]
        self.assertEqual(len(code), 10)

        cpu = ArmCpu(execution_profile="strict", sample_every=0)
        for selector in SELECTORS:
            with self.subTest(selector=selector):
                cpu.write(SELECTOR_RELOC, code)
                cpu.set_reg(UC_ARM_REG_R5, selector)
                cpu.set_reg(UC_ARM_REG_R0, 0)
                cpu.run(SELECTOR_RELOC, SELECTOR_RELOC + len(code),
                        count=5, thumb=True)
                actual = cpu.reg(UC_ARM_REG_R0) & 0xFFFF
                self.assertEqual(actual, stock_word(selector))
                if selector in stock_results:
                    self.assertEqual(actual, stock_results[selector][0])

    def test_actual_event_lookup_matches_id_and_stops_before_continuation(self):
        checked = _stock_image(self)
        image, _stock_results = checked
        entry = 0x1001B5E4
        stop_match = 0x1001B606
        stop_miss = 0x1001B60C
        # Preserve the actual PC-relative literals while relocating the code.
        window = image[entry - 0x10000000:0x1001B61C - 0x10000000]
        self.assertEqual(len(window), 0x38)
        literal_slot_base = int.from_bytes(window[0x30:0x34], "little")
        self.assertEqual(literal_slot_base, 0xF00613E4)
        # Both literal loads resolve to the same private-RAM base. The actual
        # Thumb sequence accesses the slot ID at +0xCC and pending word at +0xEC.
        id_address = literal_slot_base + 0xCC
        pending_address = literal_slot_base + 0xEC
        self.assertEqual(id_address, 0xF00614B0)
        self.assertEqual(pending_address, 0xF00614D0)

        for event_id, should_match in ((5, True), (6, False)):
            with self.subTest(event_id=event_id):
                memory = AddressSpace([
                    Region("relocated-code", 0x1000, 0x1000, True, True),
                    Region("private-event-state", 0xF0061000, 0x1000, True, False),
                ])
                cpu = ArmCpu(memory=memory, execution_profile="strict",
                             sample_every=0)
                cpu.write(0x1000, window)
                cpu.write(id_address, (5).to_bytes(2, "little"))
                initial_pending = 0x0400
                cpu.write(pending_address, initial_pending.to_bytes(2, "little"))
                cpu.set_reg(UC_ARM_REG_SP, 0x1800)
                cpu.set_reg(UC_ARM_REG_R0, event_id)
                if should_match:
                    cpu.run(0x1000, 0x1000 + (stop_match - entry),
                            count=20, thumb=True)
                else:
                    # Execute through the real compare and conditional branch,
                    # then stop at the continuation address before its first op.
                    cpu.run(0x1000, count=9, thumb=True)
                    self.assertEqual(cpu.reg(UC_ARM_REG_PC),
                                     0x1000 + (stop_miss - entry))
                actual_pending = int.from_bytes(cpu.read(pending_address, 2), "little")
                self.assertEqual(actual_pending, initial_pending | (1 if should_match else 0))

    def test_both_expired_stock_poll_counters_take_error_edge(self):
        image, _ = _stock_image(self)
        memory = AddressSpace([Region("stock-code", 0x10040000, 0x20000, True, True)])
        cpu = ArmCpu(memory=memory, execution_profile="strict", sample_every=0)
        cpu.write(0x10040000, image[0x40000:0x60000])
        for expired, retry in ((0x1005B8F8, 0x1005B904), (0x1005B9D4, 0x1005B9E0)):
            # Enter the mismatch path directly. Stop before the next poll
            # or before the error handler. Neither executes any I/O.
            for budget, end in ((1, retry), (0, 0x10043F64)):
                cpu.set_reg(UC_ARM_REG_R4, budget)
                cpu.run(expired, end, count=6, thumb=True)
                self.assertEqual(cpu.reg(UC_ARM_REG_PC), end)
                self.assertEqual(cpu.reg(UC_ARM_REG_R4), (budget - 1) & 0xffffffff)

    def test_stock_pcm_service_needs_observed_ready(self):
        from tools.audio.stock_replay import alice, secondary, SECONDARY
        rom, _ = _stock_image(self)
        sec = secondary(rom, alice(rom))
        code = 0xF0303000
        memory = AddressSpace([
            Region("stack", 0x1000, 0x1000, True, False),
            Region("mailbox-fixture", 0x82207000, 0x1000, True, False),
            Region("service-context", 0xF00AC000, 0x1000, True, False),
            Region("service-code", code, 0x3000, True, True),
        ])
        cpu = ArmCpu(memory=memory, execution_profile="strict", sample_every=0)
        cpu.write(code, sec[code - SECONDARY:code - SECONDARY + 0x3000])
        cpu.write(0xF00AC794, bytes([1]))
        cpu.set_reg(UC_ARM_REG_SP, 0x1ff0)
        for ctrl, expected in ((1, (1, 16, 32)), (2, (4, 0, 0))):
            cpu.write(0x82207E0C, struct.pack("<3H", ctrl, 16, 32))
            cpu.run(0xF03037B0, 0xF0303660, count=96, thumb=True)
            self.assertEqual(struct.unpack("<3H", cpu.read(0x82207E0C, 6)), expected)
        self.assertEqual(struct.unpack("<3H", cpu.read(0xF00AC788, 6)), (32, 16, 48))

    def test_legacy_selector_aliases_are_visible_for_large_ids(self):
        for selector in (24, 25, 6001):
            with self.subTest(selector=selector):
                self.assertNotEqual(stock_word(selector), legacy_word(selector))
        for selector in (0, 5, 7):
            with self.subTest(selector=selector):
                self.assertEqual(stock_word(selector), legacy_word(selector))

    def test_selector_input_rejects_non_register_values(self):
        for selector in (True, -1, 0x100000000, 1.5):
            with self.subTest(selector=selector):
                with self.assertRaises(ValueError):
                    stock_word(selector)


class DspLoadPreflightTests(unittest.TestCase):
    def test_selector_6001_missing_bank3_segment_is_rejected(self):
        complete = required_segments(6001)
        self.assertEqual(len(complete), 4)
        with self.assertRaisesRegex(LoadValidationError, "missing required segment"):
            validate_load(6001, complete[:-1], 0)

    def test_failed_load_result_is_rejected_even_with_complete_segments(self):
        with self.assertRaisesRegex(LoadValidationError, "result must be integer zero"):
            validate_load(6001, required_segments(6001), -1)


if __name__ == "__main__":
    unittest.main()
