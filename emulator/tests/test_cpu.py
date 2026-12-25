import struct
import unittest

from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_LR

from lavemu.cpu import ArmCpu, CpuFault
from lavemu.bus import Cirq, Gpt, GptClockGate, MmioFault
from lavemu.memory import MemoryFault


class CpuTests(unittest.TestCase):
    def test_executes_arm_instructions(self):
        cpu = ArmCpu()
        # mov r0,#5; add r0,r0,#7; bx lr
        cpu.write(0x1000, struct.pack("<III", 0xe3a00005, 0xe2800007, 0xe12fff1e))
        cpu.set_reg(UC_ARM_REG_R0, 0)
        cpu.set_reg(UC_ARM_REG_LR, 0x1100)
        cpu.run(0x1000, 0x1100)
        self.assertEqual(cpu.reg(UC_ARM_REG_R0), 12)
        self.assertEqual(cpu.memory.read(0x1000, 4), struct.pack("<I", 0xe3a00005))

    def test_executes_thumb_instructions(self):
        cpu = ArmCpu()
        # movs r0,#5; adds r0,#7; bx lr
        cpu.write(0x1000, struct.pack("<HHH", 0x2005, 0x3007, 0x4770))
        cpu.set_reg(UC_ARM_REG_LR, 0x1101)
        cpu.run(0x1000, 0x1100, thumb=True)
        self.assertEqual(cpu.reg(UC_ARM_REG_R0), 12)

    def test_host_loader_rejects_unmapped_address(self):
        cpu = ArmCpu()
        with self.assertRaises(MemoryFault):
            cpu.write(0x00400000, b"x")

    def test_conventional_cp15_is_rejected(self):
        cpu = ArmCpu()
        # mrc p15, 0, r0, c0, c0, 0
        cpu.write(0x1000, struct.pack("<I", 0xee100f10))
        with self.assertRaisesRegex(CpuFault, "target-unsupported CP15"):
            cpu.run(0x1000, 0x1004)

    def test_unmodelled_pmu_register_stops_guest(self):
        cpu = ArmCpu()
        # ldrh r0,[r1]; bx lr
        cpu.write(0x1000, struct.pack("<II", 0xe1d100b0, 0xe12fff1e))
        cpu.set_reg(UC_ARM_REG_LR, 0x1100)
        cpu.set_reg(UC_ARM_REG_R1, 0xa0700000)
        with self.assertRaisesRegex(CpuFault, "unknown PMU read"):
            cpu.run(0x1000, 0x1100)

    def test_documented_keypad_led_write_is_traced(self):
        cpu = ArmCpu()
        # mov r0,#3; strh r0,[r1]; bx lr
        code = bytes.fromhex("0300a0e3 b000c1e1 1eff2fe1")
        cpu.write(0x1000, code)
        cpu.set_reg(UC_ARM_REG_LR, 0x1100)
        cpu.set_reg(UC_ARM_REG_R1, 0xa0700c80)
        cpu.run(0x1000, 0x1100)
        led = next(device for device in cpu.mmio.devices
                   if device.__class__.__name__ == "PmuKeypadLed")
        self.assertEqual(led.events[-1]["indicator"], "on")

    def test_cirq_mask_and_eoi(self):
        cirq = Cirq()
        self.assertEqual(cirq.read(0xa00601a0, 4), 1 << 8)
        cirq.write(0xa0060020, 4, 1 << 23)
        self.assertTrue(cirq.masked & (1 << 23))
        cirq.write(0xa0060040, 4, 1 << 23)
        self.assertFalse(cirq.masked & (1 << 23))
        cirq.raise_irq(23)
        self.assertEqual(cirq.read(0xa00601a0, 4), 23)
        cirq.write(0xa00601a8, 4, 23)
        self.assertEqual(cirq.read(0xa00601a0, 4), 1 << 8)
        with self.assertRaises(MmioFault):
            cirq.read(0xa0060100, 4)

    def test_gpt_clock_gate_only_accepts_documented_enable(self):
        gate = GptClockGate()
        gate.write(0xa0010328, 4, 1 << 2)
        self.assertTrue(gate.gpt_enabled)
        with self.assertRaises(MmioFault):
            gate.write(0xa0010328, 4, 1)

    def test_gpt_init_register_subset(self):
        gate = GptClockGate()
        gpt = Gpt(gate)
        with self.assertRaises(MmioFault):
            gpt.read(0xa00c0014, 4)
        gate.write(0xa0010328, 4, 4)
        gpt.write(0xa00c0000, 4, 0)
        self.assertEqual(gpt.read(0xa00c0014, 4), 0)
        gpt.write(0xa00c0028, 4, 1)
        self.assertEqual(gpt.read(0xa00c0028, 4), 1)


if __name__ == "__main__":
    unittest.main()
