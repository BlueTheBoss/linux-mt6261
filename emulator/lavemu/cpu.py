"""Unicorn-backed ARMv5 execution adapter (not a full system emulator yet)."""

from unicorn import Uc, UcError, UC_ARCH_ARM, UC_MODE_ARM, UC_MODE_THUMB
from unicorn import UC_PROT_READ, UC_PROT_WRITE, UC_PROT_EXEC
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_INVALID
from unicorn.arm_const import UC_CPU_ARM_926, UC_ARM_REG_CPSR, UC_ARM_REG_PC
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2
from unicorn.arm_const import UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R5
from unicorn.arm_const import UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8
from unicorn.arm_const import UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11
from unicorn.arm_const import UC_ARM_REG_R12, UC_ARM_REG_SP, UC_ARM_REG_LR
from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB, CS_MODE_LITTLE_ENDIAN

from .bus import Cirq, Gpt, GptClockGate, MmioBus, PmuKeypadLed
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

    def __init__(self, memory=None, mmio=None):
        self.memory = memory or AddressSpace.mt6261()
        gate = GptClockGate()
        self.mmio = mmio or MmioBus([Cirq(), gate, Gpt(gate), PmuKeypadLed()])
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
        self.uc.hook_add(UC_HOOK_MEM_INVALID, self._invalid_access)
        self.uc.hook_add(UC_HOOK_CODE, self._check_instruction)
        self.mmio.map_unicorn(self.uc, self._mmio_fault)

    def _mmio_fault(self, detail):
        self.fault = detail + " pc=0x%08x" % self.reg(UC_ARM_REG_PC)
        self.uc.emu_stop()

    def _invalid_access(self, uc, access, address, size, value, _user):
        pc = uc.reg_read(UC_ARM_REG_PC)
        self.fault = "invalid memory access type=%d address=0x%08x size=%d pc=0x%08x" % (
            access, address, size, pc)
        return False

    def _check_instruction(self, uc, address, size, _user):
        cpsr = uc.reg_read(UC_ARM_REG_CPSR)
        thumb = bool(cpsr & (1 << 5))
        raw = bytes(uc.mem_read(address, size))
        if not raw:
            self.fault = "undecodable instruction at 0x%08x" % address
            uc.emu_stop()
            return
        if not thumb and size == 4:
            word = int.from_bytes(raw, "little")
            coprocessor_class = word & 0x0e000000 in (0x0c000000, 0x0e000000)
            coprocessor_number = (word >> 8) & 0xf
            if coprocessor_class and coprocessor_number == 15:
                # Decode only the rare rejected instruction for a useful fault.
                insn = next(self.disasm_arm.disasm(raw, address, count=1), None)
                description = ("%s %s" % (insn.mnemonic, insn.op_str)
                               if insn else "coprocessor-15 operation")
                self.fault = "target-unsupported CP15 instruction at 0x%08x: %s" % (
                    address, description)
                uc.emu_stop()

    def write(self, address, data):
        self.memory.write(address, data)
        self.uc.mem_write(address, bytes(data))

    def read(self, address, length):
        self.memory.locate(address, length)
        return bytes(self.uc.mem_read(address, length))

    def reg(self, register):
        return self.uc.reg_read(register)

    def set_reg(self, register, value):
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
