import tempfile
import unittest
from pathlib import Path

from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_R1, UC_ARM_REG_R2
from unicorn.arm_const import UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R5
from unicorn.arm_const import UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8

from lavemu.bus import MmioBus, MmioFault, SfiMacPioFixture
from lavemu.cpu import ArmCpu
from lavemu.nor import VirtualNorImage


class SfiMacFixtureTests(unittest.TestCase):
    def make_fixture(self, directory, profile):
        base = Path(directory) / "nor.img"
        overlay = Path(directory) / "nor.overlay"
        with base.open("wb") as stream:
            stream.write(b"\xff" * 0x00400000)
        nor = VirtualNorImage(base, 0x00400000, 0x1000, 0x100, overlay)
        controller = SfiMacPioFixture(nor, bytes.fromhex("ef7016"), profile,
                                      page_size=0x100, erase_size=0x1000)
        return nor, controller, base, overlay

    def command(self, controller, payload, incoming, status_profile):
        self.assertFalse(controller.read(controller.base, 4) &
                         controller.STATUS_PROFILES[status_profile]["ready"])
        padded = payload + bytes((-len(payload)) % 4)
        for offset in range(0, len(padded), 4):
            controller.write(controller.base + 0x800 + offset, 4,
                             int.from_bytes(padded[offset:offset + 4], "little"))
        controller.write(controller.base + 0x10, 4, len(payload))
        controller.write(controller.base + 0x14, 4, incoming)
        controller.write(controller.base, 4, 0x0c)
        status = controller.read(controller.base, 4)
        self.assertTrue(status & controller.STATUS_PROFILES[status_profile]["ready"])
        self.assertFalse(status & controller.STATUS_PROFILES[status_profile]["busy"])
        response = bytes(controller.read(controller.base + 0x800 + len(payload) + i, 1)
                         for i in range(incoming))
        controller.write(controller.base, 4, 0)
        return response

    def test_brom_and_da_status_candidates_are_explicit_and_distinct(self):
        for profile, ready, busy in (("brom", 1 << 2, 1 << 1),
                                     ("legacy-da", 1 << 1, 1)):
            with self.subTest(profile=profile), tempfile.TemporaryDirectory() as directory:
                nor, controller, _base, _overlay = self.make_fixture(directory, profile)
                try:
                    result = self.command(controller, b"\x9f", 3, profile)
                    self.assertEqual(result, bytes.fromhex("ef7016"))
                    self.assertEqual(controller.STATUS_PROFILES[profile]["ready"], ready)
                    self.assertEqual(controller.STATUS_PROFILES[profile]["busy"], busy)
                    self.assertFalse(controller.read(controller.base, 4) & ready)
                    self.assertTrue(any(event.get("action") == "command complete"
                                        for event in controller.events))
                finally:
                    nor.close()

    def test_read_program_status_and_erase_use_only_virtual_nor(self):
        with tempfile.TemporaryDirectory() as directory:
            nor, controller, base, overlay = self.make_fixture(directory, "legacy-da")
            try:
                self.command(controller, b"\x06", 0, "legacy-da")
                self.assertEqual(self.command(controller, b"\x05", 1, "legacy-da"), b"\x02")
                payload = b"\x02\x00\x01\x20\x12\x34\x56"
                self.command(controller, payload, 0, "legacy-da")
                self.assertEqual(nor.read(0x120, 3), b"\x12\x34\x56")
                self.assertEqual(self.command(controller, b"\x03\x00\x01\x20", 3,
                                              "legacy-da"), b"\x12\x34\x56")
                self.command(controller, b"\x06", 0, "legacy-da")
                self.command(controller, b"\x20\x00\x00\x00", 0, "legacy-da")
                self.assertEqual(nor.read(0x120, 3), b"\xff" * 3)
                self.assertEqual(base.read_bytes()[0x120:0x123], b"\xff" * 3)
                self.assertTrue(overlay.stat().st_size > 0)
            finally:
                nor.close()

    def test_unknown_mode_width_qpi_and_write_without_wren_fail_closed(self):
        with self.assertRaisesRegex(ValueError, "status profile"):
            SfiMacPioFixture(None, b"\xef\x70\x16", "default", 256, 4096)
        with tempfile.TemporaryDirectory() as directory:
            nor, controller, _base, _overlay = self.make_fixture(directory, "legacy-da")
            try:
                with self.assertRaisesRegex(MmioFault, "width"):
                    controller.read(controller.base, 2)
                with self.assertRaisesRegex(MmioFault, "QPI/SIO"):
                    controller.write(controller.base, 4, 0x1c)
                padded = (b"\x02\x00\x00\x00" + b"\xff\x00\x00\x00")
                for offset in range(0, len(padded), 4):
                    controller.write(controller.base + 0x800 + offset, 4,
                                     int.from_bytes(padded[offset:offset + 4], "little"))
                controller.write(controller.base + 0x10, 4, 5)
                controller.write(controller.base + 0x14, 4, 0)
                with self.assertRaisesRegex(MmioFault, "without WREN"):
                    controller.write(controller.base, 4, 0x0c)
            finally:
                nor.close()

    def test_guest_arm_pio_sequence_reads_synthetic_jedec_id(self):
        with tempfile.TemporaryDirectory() as directory:
            nor, controller, _base, _overlay = self.make_fixture(directory, "brom")
            try:
                cpu = ArmCpu(mmio=MmioBus([controller]), sample_every=1)
                # Actual ARM instructions write a command to guest MMIO and
                # read three response bytes back from the modeled GPRAM.
                code = bytes.fromhex(
                    "9f00a0e3 000081e5 "  # mov r0,#0x9f; str r0,[r1]
                    "0100a0e3 000082e5 "  # out length 1
                    "0300a0e3 000083e5 "  # in length 3
                    "0c00a0e3 000084e5 "  # MAC_EN | trigger
                    "0050d6e5 0170d6e5 0280d6e5 "  # ldrb r5/r7/r8,[r6 + 0/1/2]
                    "1eff2fe1")  # bx lr
                cpu.write(0x1000, code)
                cpu.set_reg(UC_ARM_REG_R1, controller.base + controller.GPRAM_OFFSET)
                cpu.set_reg(UC_ARM_REG_R2, controller.base + 0x10)
                cpu.set_reg(UC_ARM_REG_R3, controller.base + 0x14)
                cpu.set_reg(UC_ARM_REG_R4, controller.base)
                cpu.set_reg(UC_ARM_REG_R6, controller.base + controller.GPRAM_OFFSET + 1)
                cpu.set_reg(UC_ARM_REG_LR, 0x1100)
                cpu.run(0x1000, 0x1100, count=32)
                self.assertEqual([cpu.reg(register) for register in
                                  (UC_ARM_REG_R5, UC_ARM_REG_R7, UC_ARM_REG_R8)],
                                 [0xef, 0x70, 0x16])
                self.assertTrue(any(event.get("action") == "command complete"
                                    for event in controller.events))
            finally:
                nor.close()


if __name__ == "__main__":
    unittest.main()
