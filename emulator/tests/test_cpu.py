import struct
import unittest

from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_R0, UC_ARM_REG_R1
from unicorn.arm_const import UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R7
from unicorn.arm_const import UC_ARM_REG_R8, UC_ARM_REG_R12, UC_ARM_REG_SP
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_SPSR

from lavemu.cpu import ArmCpu, CpuFault
from lavemu.bus import BootMemorySetup, Cirq, Gpt, GptClockGate, MmioFault, UsbDeviceControl
from lavemu.memory import MemoryFault


class CpuTests(unittest.TestCase):
    def test_boot_memory_setup_matches_loader_widths_and_values(self):
        setup = BootMemorySetup()
        self.assertEqual(setup.read(0xA0530000, 2), 0x010c)
        self.assertEqual(setup.read(0xA0510000, 2), 3)
        setup.write(0xA0530000, 2, 0x010c)
        with self.assertRaises(MmioFault):
            setup.read(0xA0530000, 4)
        with self.assertRaises(MmioFault):
            setup.read(0xA0520000, 2)

    def test_executes_arm_instructions(self):
        cpu = ArmCpu(sample_every=1)
        # mov r0,#5; add r0,r0,#7; bx lr
        cpu.write(0x1000, struct.pack("<III", 0xe3a00005, 0xe2800007, 0xe12fff1e))
        cpu.set_reg(UC_ARM_REG_R0, 0)
        cpu.set_reg(UC_ARM_REG_LR, 0x1100)
        cpu.run(0x1000, 0x1100)
        self.assertEqual(cpu.reg(UC_ARM_REG_R0), 12)
        self.assertEqual(cpu.memory.read(0x1000, 4), struct.pack("<I", 0xe3a00005))
        self.assertEqual([item["pc"] for item in cpu.pc_samples],
                         [0x1000, 0x1004, 0x1008])

    def test_executes_thumb_instructions(self):
        cpu = ArmCpu()
        # movs r0,#5; adds r0,#7; bx lr
        cpu.write(0x1000, struct.pack("<HHH", 0x2005, 0x3007, 0x4770))
        cpu.set_reg(UC_ARM_REG_LR, 0x1101)
        cpu.run(0x1000, 0x1100, thumb=True)
        self.assertEqual(cpu.reg(UC_ARM_REG_R0), 12)

    def test_privileged_modes_keep_banked_stack_link_and_spsr(self):
        cpu = ArmCpu()
        values = {
            0x13: (0x1d, 0x1e, 0xdead0013),  # SVC
            0x12: (0x2d, 0x2e, 0xdead0012),  # IRQ
            0x11: (0x3d, 0x3e, 0xdead0011),  # FIQ
        }
        for mode, (sp, lr, spsr) in values.items():
            cpu.set_reg(UC_ARM_REG_CPSR, mode)
            cpu.set_reg(UC_ARM_REG_SP, sp)
            cpu.set_reg(UC_ARM_REG_LR, lr)
            cpu.set_reg(UC_ARM_REG_SPSR, spsr)
            cpu.set_reg(UC_ARM_REG_R8, mode << 8 | 8)
            cpu.set_reg(UC_ARM_REG_R12, mode << 8 | 12)

        for mode in (0x13, 0x12):
            cpu.set_reg(UC_ARM_REG_CPSR, mode)
            sp, lr, spsr = values[mode]
            # SVC and IRQ share r8-r12, while retaining distinct SP/LR/SPSR.
            self.assertEqual(cpu.reg(UC_ARM_REG_R8), 0x1208)
            self.assertEqual(cpu.reg(UC_ARM_REG_R12), 0x120c)
            self.assertEqual(cpu.reg(UC_ARM_REG_SP), sp)
            self.assertEqual(cpu.reg(UC_ARM_REG_LR), lr)
            self.assertEqual(cpu.reg(UC_ARM_REG_SPSR), spsr)

        cpu.set_reg(UC_ARM_REG_CPSR, 0x11)
        self.assertEqual(cpu.reg(UC_ARM_REG_R8), 0x1108)
        self.assertEqual(cpu.reg(UC_ARM_REG_R12), 0x110c)
        self.assertEqual(cpu.reg(UC_ARM_REG_SP), values[0x11][0])
        self.assertEqual(cpu.reg(UC_ARM_REG_LR), values[0x11][1])
        self.assertEqual(cpu.reg(UC_ARM_REG_SPSR), values[0x11][2])

    def test_arm7_reserved_processor_modes_are_rejected(self):
        cpu = ArmCpu()
        with self.assertRaisesRegex(CpuFault, "unsupported CPSR mode 0x16"):
            cpu.set_reg(UC_ARM_REG_CPSR, 0x16)
        # Reject the guest MSR before the ARM926 backend silently accepts a
        # mode absent from ARM7EJ-S.
        cpu.write(0x1000, struct.pack("<I", 0xe121f000))
        cpu.set_reg(UC_ARM_REG_CPSR, 0x13)
        cpu.set_reg(UC_ARM_REG_R0, 0x16)
        cpu.set_reg(UC_ARM_REG_LR, 0x1100)
        with self.assertRaisesRegex(CpuFault, "unsupported CPSR mode 0x16"):
            cpu.run(0x1000, 0x1100, count=4)

        cpu = ArmCpu()
        # MSR CPSR_c,#0x16 must be decoded as an immediate-form write too.
        cpu.write(0x1000, struct.pack("<II", 0xe321f016, 0xe12fff1e))
        cpu.set_reg(UC_ARM_REG_CPSR, 0x13)
        cpu.set_reg(UC_ARM_REG_LR, 0x1100)
        with self.assertRaisesRegex(CpuFault, "unsupported CPSR mode 0x16"):
            cpu.run(0x1000, 0x1100, count=4)

        cpu = ArmCpu()
        # Valid ARM7 mode transitions remain executable.
        cpu.write(0x1000, struct.pack("<II", 0xe121f000, 0xe12fff1e))
        cpu.set_reg(UC_ARM_REG_CPSR, 0x13)
        cpu.set_reg(UC_ARM_REG_R0, 0x1f)
        cpu.run(0x1000, count=1)
        self.assertEqual(cpu.reg(UC_ARM_REG_CPSR) & 0x1f, 0x1f)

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

    def test_guest_svc_enters_vector_and_returns_to_user(self):
        cpu = ArmCpu()
        # Vector: movs pc,lr. User: svc #0; mov r0,#9; bx lr.
        cpu.write(0x0008, struct.pack("<I", 0xe1b0f00e))
        cpu.write(0x1000, struct.pack("<III", 0xef000000, 0xe3a00009,
                                      0xe12fff1e))
        cpu.set_reg(UC_ARM_REG_CPSR, 0x10)
        cpu.set_reg(UC_ARM_REG_LR, 0x1100)
        cpu.set_reg(UC_ARM_REG_R7, 4)
        cpu.run(0x1000, 0x1100, count=10)
        event = cpu.exception_events[-1]
        self.assertEqual(event["instruction_pc"], 0x1000)
        self.assertIn("svc", event["instruction"])
        self.assertEqual(event["raw"], "000000ef")
        self.assertEqual(event["routed_to_vector"], 0x08)
        self.assertEqual(event["registers"]["r7"], 4)
        self.assertEqual(cpu.reg(UC_ARM_REG_R0), 9)
        self.assertEqual(cpu.reg(UC_ARM_REG_CPSR) & 0x1f, 0x10)

    def test_unmodelled_pmu_register_stops_guest(self):
        cpu = ArmCpu()
        # ldrh r0,[r1]; bx lr
        cpu.write(0x1000, struct.pack("<II", 0xe1d100b0, 0xe12fff1e))
        cpu.set_reg(UC_ARM_REG_LR, 0x1100)
        cpu.set_reg(UC_ARM_REG_R1, 0xa0700000)
        with self.assertRaisesRegex(CpuFault, "unknown PMU read"):
            cpu.run(0x1000, 0x1100)

    def test_upll_uses_only_legacy_halfword_access(self):
        cpu = ArmCpu()
        pll = next(device for device in cpu.mmio.devices
                   if device.__class__.__name__ == "UpllCon0")
        self.assertEqual(pll.read(0xa0170140, 2), 0)  # virtual reset profile
        pll.write(0xa0170140, 2, 1)
        self.assertEqual(pll.read(0xa0170140, 2), 1)
        with self.assertRaisesRegex(Exception, "unmodelled PLL read"):
            pll.read(0xa0170140, 4)

    def test_guest_uses_16bit_upll_read_modify_write(self):
        cpu = ArmCpu()
        # ldr r1,=UPLL_CON0; ldrh/orr/strh; bx lr
        code = struct.pack("<6I", 0xe59f100c, 0xe1d100b0, 0xe3800001,
                           0xe1c100b0, 0xe12fff1e, 0xa0170140)
        cpu.write(0x1000, code)
        cpu.set_reg(UC_ARM_REG_LR, 0x1100)
        cpu.run(0x1000, 0x1100)
        pll = next(device for device in cpu.mmio.devices
                   if device.__class__.__name__ == "UpllCon0")
        self.assertEqual(pll.value, 1)
        self.assertEqual(pll.events[-1]["width"], 2)

    def test_usb_pullup_register_accepts_only_documented_bits(self):
        cpu = ArmCpu()
        usb = next(device for device in cpu.mmio.devices
                   if device.__class__.__name__ == "UsbDeviceControl")
        self.assertEqual(usb.read(0xa0900240, 4), 0)
        usb.write(0xa0900240, 4, 1)
        self.assertTrue(usb.events[-1]["pullup"])
        usb.write(0xa0900240, 4, 0)
        self.assertFalse(usb.events[-1]["pullup"])
        with self.assertRaisesRegex(Exception, "unmodelled USB control"):
            usb.read(0xa0900240, 2)
        with self.assertRaisesRegex(Exception, "unmodelled USB control"):
            usb.write(0xa0900240, 4, 1 << 31)

    def test_usb_controller_startup_subset_is_bounded(self):
        cpu = ArmCpu()
        usb = next(device for device in cpu.mmio.devices
                   if device.__class__.__name__ == "UsbDeviceControl")
        sequence = ((0x0f, 0x80), (0x0f, 0), (0x00, 0), (0x01, 0x10),
                    (0x0e, 0), (0x11, 0x80), (0x10, 64),
                    (0x07, 3), (0x09, 2), (0x0b, 4))
        for offset, value in sequence:
            usb.write(usb.base + offset, 1, value)
        self.assertEqual(usb.read(usb.base + 0x02, 1), 0)
        with self.assertRaisesRegex(Exception, "unmodelled USB control"):
            usb.write(usb.base + 0x10, 1, 32)
        with self.assertRaisesRegex(Exception, "unmodelled USB control"):
            usb.read(usb.base + 0x24, 1)

    def test_scripted_usb_host_reset_raises_cirq_once(self):
        cirq = Cirq()
        usb = UsbDeviceControl(host_reset=True)
        usb.attach_cirq(cirq)
        cirq.write(cirq.base + 0x40, 4, 1 << 25)
        usb.write(usb.base + 0x0b, 1, 0x04)
        usb.write(usb.register, 4, usb.DPPULLUP)
        usb.advance_instruction(64)
        self.assertEqual(cirq.active_source(), 25)
        self.assertEqual(usb.read(usb.base + 0x06, 1), 0x04)
        self.assertEqual(usb.read(usb.base + 0x06, 1), 0)
        self.assertEqual(usb.events[-1]["action"], "virtual host bus reset")

    def test_guest_probe_uses_extended_virtual_reset_recovery_interval(self):
        cpu = ArmCpu(instructions_per_tick=7000, usb_host_reset=True)
        usb = next(device for device in cpu.mmio.devices
                   if device.__class__.__name__ == "ScriptedUsbDevice")
        self.assertEqual(usb.reset_recovery_instructions, 700000)

    def test_usb_phy_models_only_legacy_init_bits(self):
        cpu = ArmCpu()
        phy = next(device for device in cpu.mmio.devices
                   if device.__class__.__name__ == "UsbPhyInit")
        phy.write(0xa09108c4, 4, 0)
        phy.write(0xa09108c0, 4, 1 << 11)
        self.assertEqual(phy.read(0xa09108c0, 4), 1 << 11)
        with self.assertRaisesRegex(Exception, "unmodelled USB PHY read"):
            phy.read(0xa09108c0, 2)
        with self.assertRaisesRegex(Exception, "unmodelled USB PHY write"):
            phy.write(0xa09108c0, 4, 1 << 10)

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

    def test_guest_checkpoint_write_is_captured_even_if_later_overwritten(self):
        cpu = ArmCpu()
        # mov r0,#8; ldr r1,=0x3008; str r0,[r1]; bx lr
        code = bytes.fromhex("0800a0e3 04109fe5 000081e5 1eff2fe1")
        cpu.write(0x1000, code + struct.pack("<I", 0x3008))
        cpu.set_reg(UC_ARM_REG_LR, 0x1100)
        cpu.run(0x1000, 0x1100)
        self.assertEqual(cpu.trace_write_events[0]["value"], 8)
        self.assertEqual(cpu.trace_write_events[0]["address"], 0x3008)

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
        gate.write(0xa0010324, 4, 1 << 2)
        self.assertTrue(gate.usb_enabled)
        self.assertEqual(gate.events[-1]["action"],
                         "enable USB clock (legacy CLR write)")
        with self.assertRaises(MmioFault):
            gate.write(0xa0010328, 4, 1)
        with self.assertRaises(MmioFault):
            gate.write(0xa0010324, 4, 1)

    def test_gpt_init_register_subset(self):
        gate = GptClockGate()
        gpt = Gpt(gate, Cirq())
        with self.assertRaises(MmioFault):
            gpt.read(0xa00c0014, 4)
        gate.write(0xa0010328, 4, 4)
        gpt.write(0xa00c0000, 4, 0)
        self.assertEqual(gpt.read(0xa00c0014, 4), 0)
        gpt.write(0xa00c0028, 4, 1)
        self.assertEqual(gpt.read(0xa00c0028, 4), 1)

    def test_gpt_virtual_tick_raises_cirq(self):
        gate = GptClockGate()
        cirq = Cirq()
        gpt = Gpt(gate, cirq, instructions_per_tick=2)
        gate.write(0xa0010328, 4, 4)
        cirq.write(0xa0060040, 4, 1 << 23)
        gpt.write(0xa00c0004, 4, 160)
        gpt.write(0xa00c0028, 4, 1)
        gpt.write(0xa00c0000, 4, 0xc000)
        gpt.advance_instruction()
        self.assertEqual(gpt.timer_events, 0)
        gpt.advance_instruction()
        self.assertEqual(gpt.timer_events, 1)
        self.assertEqual(cirq.active_source(), 23)
        self.assertEqual(gpt.read(0xa00c0010, 4), 1)
        self.assertEqual(gpt.read(0xa00c0010, 4), 0)

    def test_gpt4_coherent_timeline_matches_gpt1_tick_rate(self):
        gate = GptClockGate()
        cirq = Cirq()
        gpt = Gpt(gate, cirq, instructions_per_tick=1000)
        gate.write(0xa0010328, 4, 4)
        cirq.write(0xa0060040, 4, 1 << 23)
        gpt.write(0xa00c0004, 4, 160)
        gpt.write(0xa00c0028, 4, 1)
        gpt.write(0xa00c0000, 4, 0xc000)
        for _ in range(500):
            gpt.advance_instruction()
        # Halfway through a 10 ms tick: GPT4 advanced exactly 130,205 ticks, no IRQ yet.
        self.assertEqual(gpt.gpt4_dat, 130205)
        self.assertEqual(gpt.timer_events, 0)
        for _ in range(500):
            gpt.advance_instruction()
        self.assertEqual(gpt.gpt4_dat, 260410)
        self.assertEqual(gpt.timer_events, 1)
        self.assertEqual(cirq.active_source(), 23)
        # Verify 32-bit wrap-around cleanly preserves delta modulo 2^32.
        gpt.gpt4_dat = 0xfffffffe
        gpt.advance_instruction()
        self.assertLess(gpt.gpt4_dat, 500)

    def test_gpt_advance_instructions_matches_single_step_exactly(self):
        gate_a, cirq_a = GptClockGate(), Cirq()
        gate_b, cirq_b = GptClockGate(), Cirq()
        gate_a.write(0xa0010328, 4, 4)
        gate_b.write(0xa0010328, 4, 4)
        cirq_a.write(0xa0060040, 4, 1 << 23)
        cirq_b.write(0xa0060040, 4, 1 << 23)
        gpt_a = Gpt(gate_a, cirq_a, instructions_per_tick=10000)
        gpt_b = Gpt(gate_b, cirq_b, instructions_per_tick=10000)
        for gpt in (gpt_a, gpt_b):
            gpt.write(0xa00c0004, 4, 160)
            gpt.write(0xa00c0028, 4, 1)
            gpt.write(0xa00c0000, 4, 0xc000)
        for step in (1, 7, 999, 10000, 12345):
            for _ in range(step):
                gpt_a.advance_instruction()
            gpt_b.advance_instructions(step)
            self.assertEqual(gpt_a.gpt4_dat, gpt_b.gpt4_dat)
            self.assertEqual(gpt_a.gpt4_frac_remainder, gpt_b.gpt4_frac_remainder)
            self.assertEqual(gpt_a.instruction_remainder, gpt_b.instruction_remainder)
            self.assertEqual(gpt_a.timer_events, gpt_b.timer_events)
            self.assertEqual(cirq_a.pending, cirq_b.pending)

    def test_accelerated_profile_matches_strict_on_arm_loop(self):
        code = (
            struct.pack("<I", 0xE3A00000) +  # mov r0, #0
            struct.pack("<I", 0xE2800001) +  # add r0, r0, #1
            struct.pack("<I", 0xE3500032) +  # cmp r0, #50
            struct.pack("<I", 0x1AFFFFFC)    # bne -4
        )
        results = []
        for profile in ("strict", "accelerated"):
            cpu = ArmCpu(execution_profile=profile)
            cpu.write(0x8000, code)
            regs = cpu.run(0x8000, until=0x8010, count=1000)
            results.append(regs[UC_ARM_REG_R0])
        self.assertEqual(results, [50, 50])
        with self.assertRaises(ValueError):
            ArmCpu(execution_profile="invalid-profile")

    def test_gpt4_acceleration_does_not_change_gpt1_irq_cadence(self):
        gate = GptClockGate()
        cirq = Cirq()
        gpt = Gpt(gate, cirq, instructions_per_tick=4,
                  gpt4_instructions_per_step=1)
        gate.write(0xa0010328, 4, 4)
        cirq.write(0xa0060040, 4, 1 << 23)
        gpt.write(0xa00c0004, 4, 160)
        gpt.write(0xa00c0028, 4, 1)
        gpt.write(0xa00c0000, 4, 0xc000)
        for _ in range(3):
            gpt.advance_instruction()
        self.assertEqual(gpt.gpt4_dat, 3 * 260410)
        self.assertEqual(gpt.timer_events, 0)
        gpt.advance_instruction()
        self.assertEqual(gpt.gpt4_dat, 4 * 260410)
        self.assertEqual(gpt.timer_events, 1)
        self.assertEqual(cirq.active_source(), 23)

    def test_irq_exception_vector_and_return(self):
        cpu = ArmCpu()
        cpu.write(0x1000, struct.pack("<II", 0xe3a03001, 0xeafffffe))
        cpu.write(0x0018, struct.pack("<I", 0xe59ff018))  # ldr pc,[pc,#24]
        cpu.write(0x0038, struct.pack("<I", 0x2000))
        cpu.write(0x2000, struct.pack("<III", 0xe5812000, 0xe3a00007,
                                     0xe25ef004))  # EOI; mov r0,#7; subs pc,lr,#4
        cpu.set_reg(UC_ARM_REG_CPSR, 0x53)  # SVC, IRQ enabled
        cpu.set_reg(UC_ARM_REG_R1, 0xa00601a8)
        cpu.set_reg(UC_ARM_REG_R2, 23)
        cpu.cirq.write(0xa0060040, 4, 1 << 23)
        cpu.cirq.raise_irq(23)
        cpu.run(0x1000, count=8)
        self.assertEqual(cpu.irq_deliveries, 1)
        self.assertEqual(cpu.reg(UC_ARM_REG_R0), 7)
        self.assertEqual(cpu.reg(UC_ARM_REG_R3), 1)  # interrupted insn retried


if __name__ == "__main__":
    unittest.main()
