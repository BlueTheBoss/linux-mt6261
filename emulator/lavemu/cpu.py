"""Unicorn-backed ARMv5 execution adapter (not a full system emulator yet)."""

from unicorn import Uc, UcError, UC_ARCH_ARM, UC_MODE_ARM, UC_MODE_THUMB
from unicorn import UC_PROT_READ, UC_PROT_WRITE, UC_PROT_EXEC
from unicorn import UC_HOOK_BLOCK, UC_HOOK_CODE, UC_HOOK_INTR, UC_HOOK_MEM_INVALID, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_CPU_ARM_926, UC_ARM_REG_CPSR, UC_ARM_REG_PC
from unicorn.arm_const import UC_ARM_REG_SPSR
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2
from unicorn.arm_const import UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R5
from unicorn.arm_const import UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9
from unicorn.arm_const import UC_ARM_REG_R10, UC_ARM_REG_R11, UC_ARM_REG_R12
from unicorn.arm_const import UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8
from unicorn.arm_const import UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11
from unicorn.arm_const import UC_ARM_REG_R12, UC_ARM_REG_SP, UC_ARM_REG_LR
from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB, CS_MODE_LITTLE_ENDIAN

from .bus import BootMemorySetup, Cirq, Gpt, GptClockGate, KeypadGpio, KeypadMatrix
from .bus import MmioBus, PmuKeypadLed, UpllCon0, VirtualRtcRegisters
from .bus import VirtualLcdClock, VirtualLcdPanel
from .bus import ScriptedUsbDevice, UsbDeviceControl, UsbPhyInit
from .memory import AddressSpace


class CpuFault(RuntimeError):
    pass


class ArmCpu:
    """ARM926 is an interim ARMv5TE execution backend candidate.

    CP15/exception fidelity is not yet target-compatible. This adapter exists
    to validate actual ARM/Thumb instruction execution and memory boundaries.
    """

    REGISTERS = (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
                 UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
                 UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11,
                 UC_ARM_REG_R12, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC)
    ARM7EJS_MODES = frozenset((0x10, 0x11, 0x12, 0x13, 0x17, 0x1b, 0x1f))
    EXECUTION_PROFILES = ("strict", "accelerated")

    def __init__(self, memory=None, mmio=None, instructions_per_tick=10000,
                 sample_every=250000, usb_host_reset=False,
                 usb_host_enumerate=False, usb_host_serial=False,
                 usb_host_serial_race=False,
                 usb_ep1_irq_delay=512,
                 usb_host_keypad=False, usb_host_led=False,
                 usb_host_rtc=False,
                 rtc_profile=None,
                 usb_host_memory=False,
                 usb_host_rootfs=False,
                 usb_host_rootfs_apps=False,
                 usb_host_hush=False,
                 usb_host_recovery=False,
                 usb_host_commands=None, usb_host_responses=None,
                 stop_on_usb_complete=False,
                 msdc_controller=None, lcd_panel=None,
                 gpt4_instructions_per_step=None,
                 execution_profile="strict",
                 allow_upll_word_access=False,
                 cache_model=None):
        if execution_profile not in self.EXECUTION_PROFILES:
            raise ValueError("unknown execution profile: %s" % execution_profile)
        self.execution_profile = execution_profile
        self.memory = memory or AddressSpace.mt6261()
        if lcd_panel is not None and lcd_panel not in VirtualLcdPanel.IDS:
            raise ValueError("unknown virtual LCD panel profile")
        gate = GptClockGate(lcd_enabled=lcd_panel is not None)
        cirq = Cirq()
        keypad = KeypadMatrix()
        usb = (ScriptedUsbDevice(host_enumerate=usb_host_enumerate,
                                 host_serial=usb_host_serial or usb_host_keypad,
                                 host_serial_race=usb_host_serial_race,
                                 ep1_irq_delay=usb_ep1_irq_delay,
                                 host_keypad=usb_host_keypad,
                                 host_led=usb_host_led,
                                 host_rtc=usb_host_rtc,
                                 host_memory=usb_host_memory,
                                 host_rootfs=usb_host_rootfs,
                                 host_rootfs_apps=usb_host_rootfs_apps,
                                 host_hush=usb_host_hush,
                                 host_recovery=usb_host_recovery,
                                 host_commands=usb_host_commands,
                                 host_responses=usb_host_responses,
                                 # Virtual reset-to-first-setup separation gives
                                 # the guest UDC more than one interrupt window
                                 # to finish handling bus reset before EP0 data.
                                 reset_recovery_instructions=instructions_per_tick * 100)
               if usb_host_reset or usb_host_enumerate or usb_host_serial or usb_host_serial_race or usb_host_keypad or usb_host_led or usb_host_rtc or usb_host_memory or usb_host_rootfs
               or usb_host_rootfs_apps or usb_host_hush or usb_host_recovery
               or usb_host_commands
               else UsbDeviceControl())
        usb.attach_cirq(cirq)
        if isinstance(usb, ScriptedUsbDevice):
            usb.attach_keypad(keypad)
        cirq.usb = usb
        devices = [
            BootMemorySetup(cache_model=cache_model), KeypadGpio(lcd_enabled=lcd_panel is not None),
            keypad, cirq, gate,
            Gpt(gate, cirq, instructions_per_tick,
                gpt4_instructions_per_step),
            PmuKeypadLed(virtual_reset_value=0 if usb_host_led else None,
                         lcd_enabled=lcd_panel is not None),
            UpllCon0(allow_word_access=allow_upll_word_access), usb, UsbPhyInit()
        ]
        if cache_model is not None:
            from .cache import AhbMpuMmioDevice
            devices.append(AhbMpuMmioDevice(cache_model))
        # Memory-profile runs can use the established RTC-enabled emulator
        # image as their matched control; its read-only driver probes at boot.
        if rtc_profile is not None:
            devices.append(VirtualRtcRegisters(rtc_profile))
        elif usb_host_rtc or usb_host_memory:
            devices.append(VirtualRtcRegisters())
        if lcd_panel is not None:
            devices.extend((VirtualLcdPanel(lcd_panel), VirtualLcdClock()))
        if msdc_controller is not None:
            devices.append(msdc_controller)
        self.mmio = mmio or MmioBus(devices)
        self.cirq = next((device for device in self.mmio.devices
                          if isinstance(device, Cirq)), None)
        self.gpt = next((device for device in self.mmio.devices
                         if isinstance(device, Gpt)), None)
        self.usb = next((device for device in self.mmio.devices
                         if isinstance(device, UsbDeviceControl)), None)
        self.keypad = next((device for device in self.mmio.devices
                            if isinstance(device, KeypadMatrix)), None)
        self.msdc = msdc_controller
        self.irq_deliveries = 0
        self.instruction_count = 0
        self.sample_every = sample_every
        self.stop_on_usb_complete = stop_on_usb_complete
        self.pc_samples = []
        self.trace_write_events = []
        self.exception_events = []
        self.uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        self.uc.ctl_set_cpu_model(UC_CPU_ARM_926)
        for region in self.memory.regions:
            perms = UC_PROT_READ
            if region.writable:
                perms |= UC_PROT_WRITE
            if region.executable:
                perms |= UC_PROT_EXEC
            start = region.base & ~0xfff
            end = (region.end + 0xfff) & ~0xfff
            self.uc.mem_map(start, end - start, perms)
            if region.data:
                self.uc.mem_write(region.base, bytes(region.data))
        self.fault = None
        self.disasm_arm = Cs(CS_ARCH_ARM, CS_MODE_ARM | CS_MODE_LITTLE_ENDIAN)
        self.disasm_thumb = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
        self._next_sample_instruction = sample_every if sample_every else None
        self.uc.hook_add(UC_HOOK_MEM_INVALID, self._invalid_access)
        if self.execution_profile == "accelerated":
            self.code_hook = self.uc.hook_add(UC_HOOK_BLOCK, self._check_block)
        else:
            self.code_hook = self.uc.hook_add(UC_HOOK_CODE, self._check_instruction)
        self.uc.hook_add(UC_HOOK_INTR, self._interrupt)
        self.uc.hook_add(UC_HOOK_MEM_WRITE, self._trace_write,
                         begin=0x3008, end=0x300b)
        self.mmio.map_unicorn(self.uc, self._mmio_fault)

    def _trace_write(self, uc, _access, address, size, value, _user):
        self.trace_write_events.append({"instruction": self.instruction_count,
                                        "pc": uc.reg_read(UC_ARM_REG_PC),
                                        "address": address, "size": size,
                                        "value": value & 0xffffffff})

    def _mmio_fault(self, detail):
        self.fault = detail + " pc=0x%08x" % self.reg(UC_ARM_REG_PC)
        self.uc.emu_stop()

    def _invalid_access(self, uc, access, address, size, value, _user):
        pc = uc.reg_read(UC_ARM_REG_PC)
        self.fault = "invalid memory access type=%d address=0x%08x size=%d pc=0x%08x" % (
            access, address, size, pc)
        return False

    def _interrupt(self, uc, interrupt_number, _user):
        address = uc.reg_read(UC_ARM_REG_PC)
        cpsr = uc.reg_read(UC_ARM_REG_CPSR)
        thumb = bool(cpsr & (1 << 5))
        size = 2 if thumb else 4
        instruction_address = (address - size) & 0xffffffff
        try:
            raw = bytes(uc.mem_read(instruction_address, size))
        except UcError:
            raw = b""
        disassembler = self.disasm_thumb if thumb else self.disasm_arm
        insn = next(disassembler.disasm(raw, instruction_address, count=1), None)
        event = {
            "number": interrupt_number,
            "pc": address,
            "instruction_pc": instruction_address,
            "cpsr": cpsr,
            "thumb": thumb,
            "raw": raw.hex(),
            "instruction": ((insn.mnemonic + " " + insn.op_str).strip()
                            if insn else "unknown"),
            "registers": {
                "r%d" % index: uc.reg_read(register)
                for index, register in enumerate((UC_ARM_REG_R0, UC_ARM_REG_R1,
                    UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R5,
                    UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9,
                    UC_ARM_REG_R10, UC_ARM_REG_R11, UC_ARM_REG_R12))
            },
            "sp": uc.reg_read(UC_ARM_REG_SP),
            "lr": uc.reg_read(UC_ARM_REG_LR),
        }
        self.exception_events.append(event)
        if interrupt_number == 2:  # ARM SVC/SWI
            # Enter the target's low-vector SVC handler. Keep the exception
            # frame in Unicorn's banked SVC registers so Linux executes its
            # own syscall dispatch and return path.
            uc.reg_write(UC_ARM_REG_CPSR, (cpsr & ~0x3f) | 0x13 | 0x80)
            uc.reg_write(UC_ARM_REG_SPSR, cpsr)
            uc.reg_write(UC_ARM_REG_LR, address)
            uc.reg_write(UC_ARM_REG_PC, 0x08)
            event["routed_to_vector"] = 0x08
            return
        self.fault = ("unsupported guest CPU exception intno=%d pc=0x%08x "
                      "insn_pc=0x%08x cpsr=0x%08x instruction=%s raw=%s" %
                      (interrupt_number, address, instruction_address, cpsr,
                       event["instruction"], event["raw"] or "unavailable"))
        uc.emu_stop()

    def _check_instruction(self, uc, address, size, _user):
        self.instruction_count += 1
        cpsr = uc.reg_read(UC_ARM_REG_CPSR)
        if self.sample_every and self.instruction_count % self.sample_every == 0:
            self.pc_samples.append({"instruction": self.instruction_count,
                                    "pc": address,
                                    "r0": uc.reg_read(UC_ARM_REG_R0),
                                    "lr": uc.reg_read(UC_ARM_REG_LR),
                                    "cpsr": cpsr})
        if self.gpt:
            self.gpt.advance_instruction()
        if self.usb:
            self.usb.advance_instruction(self.instruction_count)
            if (self.stop_on_usb_complete and
                    getattr(self.usb, "serial_test_complete", False)):
                uc.emu_stop()
        if self.keypad:
            self.keypad.advance_instruction(self.instruction_count)
        if self._maybe_take_irq(address, cpsr):
            return
        if (cpsr & (1 << 5)) or size != 4:
            return
        raw = bytes(uc.mem_read(address, size))
        if not raw:
            self.fault = "undecodable instruction at 0x%08x" % address
            uc.emu_stop()
            return
        word = int.from_bytes(raw, "little")
        if (word & 0x0db0f000) == 0x0120f000:
            if self._reserved_cpsr_mode_write(word, cpsr, address):
                uc.emu_stop()
                return
        if (word & 0x0e000000) in (0x0c000000, 0x0e000000) and ((word >> 8) & 0xf) == 15:
            # Decode only the rare rejected instruction for a useful fault.
            insn = next(self.disasm_arm.disasm(raw, address, count=1), None)
            description = ("%s %s" % (insn.mnemonic, insn.op_str)
                           if insn else "coprocessor-15 operation")
            self.fault = "target-unsupported CP15 instruction at 0x%08x: %s" % (
                address, description)
            uc.emu_stop()

    def _reserved_cpsr_mode_write(self, word, cpsr, address):
        """Reject guest MSR attempts to enter modes absent on ARM7EJ-S."""
        condition = word >> 28
        n, z, c, v = ((cpsr >> 31) & 1, (cpsr >> 30) & 1,
                      (cpsr >> 29) & 1, (cpsr >> 28) & 1)
        conditions = (z, not z, c, not c, n, not n, v, not v,
                      c and not z, not c or z, n == v, n != v,
                      not z and n == v, z or n != v, True, False)
        if not conditions[condition]:
            return False

        register_form = (word & 0x0fb0f000) == 0x0120f000
        immediate_form = (word & 0x0fb0f000) == 0x0320f000
        if register_form and (word & 0x00000ff0):
            return False  # MSR register form fixes bits 11:4 to zero.
        if (not register_form and not immediate_form) or word & (1 << 22):
            return False  # Not an MSR to CPSR.
        if not ((word >> 16) & 1):
            return False  # CPSR control field is not selected.
        if (cpsr & 0x1f) == 0x10:
            return False  # User mode cannot update CPSR control bits.

        if register_form:
            source = word & 0xf
            value = self.uc.reg_read(self.REGISTERS[source])
        else:
            immediate = word & 0xff
            rotate = ((word >> 8) & 0xf) * 2
            value = ((immediate >> rotate) | (immediate << (32 - rotate))) \
                & 0xffffffff if rotate else immediate
        mode = value & 0x1f
        if mode in self.ARM7EJS_MODES:
            return False
        self.fault = "ARM7EJ-S unsupported CPSR mode 0x%02x at 0x%08x" % (
            mode, address)
        return True

    def _maybe_take_irq(self, address, cpsr=None):
        if not self.cirq:
            return False
        if cpsr is None:
            cpsr = self.reg(UC_ARM_REG_CPSR)
        if cpsr & (1 << 7):  # CPSR.I masks IRQ
            return False
        if self.cirq.active_source() is None:
            return False
        # Kernel guest instructions execute ARM state. This hook runs before
        # the current instruction; LR_irq is set so `subs pc,lr,#4` retries it.
        self.set_reg(UC_ARM_REG_CPSR, (cpsr & ~0x3f) | 0x12 | 0x80)
        self.set_reg(UC_ARM_REG_SPSR, cpsr)
        self.set_reg(UC_ARM_REG_LR, address + 4)
        self.set_reg(UC_ARM_REG_PC, 0x18)
        self.irq_deliveries += 1
        return True

    def write(self, address, data):
        self.memory.write(address, data)
        self.uc.mem_write(address, bytes(data))

    def read(self, address, length):
        self.memory.locate(address, length)
        return bytes(self.uc.mem_read(address, length))

    def reg(self, register):
        return self.uc.reg_read(register)

    def set_reg(self, register, value):
        if register == UC_ARM_REG_CPSR and (value & 0x1f) not in self.ARM7EJS_MODES:
            raise CpuFault("ARM7EJ-S unsupported CPSR mode 0x%02x" % (value & 0x1f))
        self.uc.reg_write(register, value)

    def run(self, entry, until=0, count=1000, thumb=False):
        """Execute real guest instructions with a strict instruction budget."""
        self.fault = None
        mode = UC_MODE_THUMB if thumb else UC_MODE_ARM
        try:
            self.uc.emu_start(entry | (1 if thumb else 0), until, count=count)
        except UcError as exc:
            raise CpuFault(self.fault or "CPU execution fault at PC 0x%08x: %s" %
                           (self.reg(UC_ARM_REG_PC), exc)) from exc
        if self.fault:
            raise CpuFault(self.fault)
        if until and self.reg(UC_ARM_REG_PC) != until:
            raise CpuFault("instruction budget exhausted or execution stopped at PC 0x%08x" %
                           self.reg(UC_ARM_REG_PC))
        return {reg: self.reg(reg) for reg in self.REGISTERS[:15]}

    def _check_block(self, uc, address, size, _user):
        # Basic-block hook for the explicit accelerated development profile.
        # Preserves coherent GPT1/GPT4 timing, MMIO callbacks, memory bounds,
        # and IRQ/exception routing while avoiding per-instruction Python cost.
        count = (size >> 2) if size >= 4 else 1
        self.instruction_count += count
        if (self._next_sample_instruction is not None and
                self.instruction_count >= self._next_sample_instruction):
            cpsr = uc.reg_read(UC_ARM_REG_CPSR)
            self.pc_samples.append({"instruction": self.instruction_count,
                                    "pc": address,
                                    "r0": uc.reg_read(UC_ARM_REG_R0),
                                    "lr": uc.reg_read(UC_ARM_REG_LR),
                                    "cpsr": cpsr})
            while self.instruction_count >= self._next_sample_instruction:
                self._next_sample_instruction += self.sample_every
        if self.gpt:
            self.gpt.advance_instructions(count)
        if self.usb:
            self.usb.advance_instruction(self.instruction_count)
            if (self.stop_on_usb_complete and
                    getattr(self.usb, "serial_test_complete", False)):
                uc.emu_stop()
                return
        if self.keypad:
            self.keypad.advance_instruction(self.instruction_count)
        if self.cirq and self.cirq.active_source() is not None:
            self._maybe_take_irq(address)

    def run_untraced_to(self, entry, until, count):
        """Run guest code without Python instruction hooks to a fixed boundary.

        Memory/ROM permissions and MMIO callbacks remain active. Use only for
        reviewed code that does not depend on modeled timer/IRQ scheduling;
        the caller must restore hooks before entering the kernel.
        """
        self.fault = None
        self.uc.hook_del(self.code_hook)
        try:
            self.uc.emu_start(entry, until, count=count)
        except UcError as exc:
            raise CpuFault(self.fault or "CPU execution fault at PC 0x%08x: %s" %
                           (self.reg(UC_ARM_REG_PC), exc)) from exc
        finally:
            if self.execution_profile == "accelerated":
                self.code_hook = self.uc.hook_add(UC_HOOK_BLOCK, self._check_block)
            else:
                self.code_hook = self.uc.hook_add(UC_HOOK_CODE, self._check_instruction)
        if self.fault:
            raise CpuFault(self.fault)
        if self.reg(UC_ARM_REG_PC) != until:
            raise CpuFault("untraced instruction budget exhausted at PC 0x%08x" %
                           self.reg(UC_ARM_REG_PC))
