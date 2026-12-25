"""Sparse, strict MMIO models for LavEmu."""


class MmioFault(ValueError):
    pass


class PmuKeypadLed:
    """Narrow model of PMU_KPLED_CON0, not a PMU block model."""

    base = 0xA0700000
    size = 0x10000
    register = 0xA0700C80

    def __init__(self):
        self.value = None  # cold reset value is not established
        self.events = []

    def read(self, address, size):
        if address != self.register or size != 2:
            raise MmioFault("unknown PMU read 0x%08x width=%d" % (address, size))
        if self.value is None:
            raise MmioFault("PMU_KPLED_CON0 reset/read value is unknown")
        return self.value

    def write(self, address, size, value):
        if address != self.register or size != 2:
            raise MmioFault("unknown PMU write 0x%08x width=%d" % (address, size))
        if value not in (0, 3):
            raise MmioFault("unverified PMU_KPLED_CON0 value 0x%x" % value)
        self.value = value
        self.events.append({"register": address, "width": size, "value": value,
                            "indicator": "off" if value == 0 else "on"})


class UpllCon0:
    """Single UPLL_CON0 halfword, with an explicit virtual reset value."""

    base = 0xA0170000
    size = 0x1000
    register = base + 0x140

    def __init__(self):
        # Zero is only the deterministic emulator reset profile, not silicon
        # reset evidence. The modeled Linux path reads then sets bit zero.
        self.value = 0
        self.events = []

    def read(self, address, size):
        if address != self.register or size != 2:
            raise MmioFault("unmodelled PLL read 0x%08x width=%d" %
                            (address, size))
        return self.value

    def write(self, address, size, value):
        if address != self.register or size != 2 or value not in (0, 1):
            raise MmioFault("unmodelled PLL write 0x%08x width=%d value=0x%x" %
                            (address, size, value))
        self.value = value
        self.events.append({"register": address, "width": size,
                            "value": value, "action": "UPLL_CON0"})


class UsbDeviceControl:
    """USB startup subset plus an optional scripted host-reset event."""

    base = 0xA0900000
    size = 0x1000
    register = base + 0x240
    DPPULLUP = 1 << 0
    NULLPKT_FIX = 1 << 5

    def __init__(self, host_reset=False):
        # A deterministic virtual reset case only; cold silicon state unknown.
        self.value = 0
        self.registers = {}
        self.events = []
        self.host_reset = host_reset
        self.cirq = None
        self.instruction = 0
        self.reset_due = None
        self.bus_status = 0
        self.bus_irq_enable = 0

    def attach_cirq(self, cirq):
        self.cirq = cirq

    def advance_instruction(self, instruction):
        self.instruction = instruction
        if (self.host_reset and self.reset_due is not None and
                instruction >= self.reset_due):
            self.reset_due = None
            if self.bus_irq_enable & 0x04:
                self.bus_status |= 0x04
                if self.cirq:
                    self.cirq.raise_irq(25)
                self.events.append({"action": "virtual host bus reset",
                                    "instruction": instruction})

    def read(self, address, size):
        if address == self.register and size == 4:
            return self.value
        offset = address - self.base
        if size == 1 and offset == 0x06:
            value = self.bus_status
            self.bus_status = 0
            return value
        if size == 1 and offset in (0x02, 0x04):
            # No emulated host is attached: no USB status/endpoint IRQ pending.
            return 0
        if size == 1 and offset in self.registers:
            return self.registers[offset]
        raise MmioFault("unmodelled USB control read 0x%08x width=%d" %
                        (address, size))

    def write(self, address, size, value):
        allowed = self.DPPULLUP | self.NULLPKT_FIX
        if address == self.register and size == 4:
            if value & ~allowed:
                raise MmioFault("unmodelled USB control write 0x%08x width=%d value=0x%x" %
                                (address, size, value))
            previous = self.value
            self.value = value
            if (self.host_reset and value & self.DPPULLUP and
                    not (previous & self.DPPULLUP)):
                self.reset_due = self.instruction + 64
            self.events.append({"register": address, "width": size,
                                "value": value,
                                "pullup": bool(value & self.DPPULLUP)})
            return
        offset = address - self.base
        startup_values = {0x0f: (0x80, 0), 0x00: (0,), 0x01: (0x10,),
                          0x0e: (0,), 0x11: (0x80,), 0x10: (64,),
                          0x07: (3,), 0x09: (2,), 0x0b: (4,)}
        if size != 1 or offset not in startup_values or value not in startup_values[offset]:
            raise MmioFault("unmodelled USB control write 0x%08x width=%d value=0x%x" %
                            (address, size, value))
        self.registers[offset] = value
        if offset == 0x0b:
            self.bus_irq_enable = value
        self.events.append({"register": address, "width": size,
                            "value": value, "action": "startup write"})


class UsbPhyInit:
    """Two USB PHY control words used by the documented cold-init sequence."""

    base = 0xA0910000
    size = 0x1000
    CON0 = base + 0x8c0
    CON4 = base + 0x8c4
    VALUES = {CON0: 1 << 11, CON4: 1 << 15}

    def __init__(self):
        # Values are a deterministic virtual reset profile, not silicon data.
        self.values = {self.CON0: 0, self.CON4: 0}
        self.events = []

    def read(self, address, size):
        if address not in self.VALUES or size != 4:
            raise MmioFault("unmodelled USB PHY read 0x%08x width=%d" %
                            (address, size))
        return self.values[address]

    def write(self, address, size, value):
        allowed = self.VALUES.get(address)
        if allowed is None or size != 4 or value & ~allowed:
            raise MmioFault("unmodelled USB PHY write 0x%08x width=%d value=0x%x" %
                            (address, size, value))
        self.values[address] = value
        self.events.append({"register": address, "width": size,
                            "value": value})


class Cirq:
    """Evidence-scoped model of the CIRQ registers used by Linux init/IRQ."""

    base = 0xA0060000
    size = 0x1000
    NOIRQ = 1 << 8
    SOURCE_MASK = 0x3f

    def __init__(self):
        # Deterministic emulator reset scenario; this is not a claim about the
        # silicon's power-on pending state or mask reset values.
        self.pending = []
        self.masked = (1 << 64) - 1
        self.sensitivity = 0
        self.fsel0 = 0
        self.events = []

    def read(self, address, size):
        if size != 4:
            raise MmioFault("CIRQ access width %d is not modelled" % size)
        offset = address - self.base
        if offset == 0x1a0:
            source = self.active_source()
            if source is None:
                return self.NOIRQ
            return source & self.SOURCE_MASK
        if offset == 0x180:
            return self.fsel0
        raise MmioFault("unknown CIRQ read 0x%08x" % address)

    def write(self, address, size, value):
        if size != 4:
            raise MmioFault("CIRQ access width %d is not modelled" % size)
        offset = address - self.base
        if offset in (0x20, 0x24):
            shift = 0 if offset == 0x20 else 32
            self.masked |= (value & 0xffffffff) << shift
        elif offset in (0x40, 0x44):
            shift = 0 if offset == 0x40 else 32
            self.masked &= ~((value & 0xffffffff) << shift)
        elif offset == 0x80:
            self.sensitivity |= value
        elif offset == 0x180:
            self.fsel0 = value
        elif offset == 0x1a8:
            source = value & self.SOURCE_MASK
            if source in self.pending:
                self.pending.remove(source)
            self.events.append({"register": address, "width": size,
                                "value": value, "action": "eoi"})
            return
        else:
            raise MmioFault("unknown CIRQ write 0x%08x" % address)
        self.events.append({"register": address, "width": size,
                            "value": value, "action": "write"})

    def raise_irq(self, source):
        if not 0 <= source <= self.SOURCE_MASK:
            raise ValueError("CIRQ source outside six-bit range")
        if source not in self.pending:
            self.pending.append(source)

    def active_source(self):
        for source in self.pending:
            if not (self.masked & (1 << source)):
                return source
        return None


class GptClockGate:
    """Evidence-scoped GPT and USB clock-gate writes, not a clock tree."""

    base = 0xA0010000
    size = 0x1000
    enable_register = 0xA0010328
    usb_clear_register = 0xA0010324
    GPT_BIT = 1 << 2
    USB_BIT = 1 << 2

    def __init__(self):
        self.gpt_enabled = False  # explicit deterministic virtual reset case
        self.usb_enabled = False  # virtual reset assumption; silicon unknown
        self.events = []

    def read(self, address, size):
        if address == 0xA0010308 and size == 4:
            # Only the modeled GPT bit is known; other gate bits are unknown.
            if not self.events:
                raise MmioFault("clock-gate reset state is unknown")
            return 0 if self.gpt_enabled else self.GPT_BIT
        raise MmioFault("unknown clock-gate read 0x%08x width=%d" % (address, size))

    def write(self, address, size, value):
        if address == self.usb_clear_register and size == 4 and value == self.USB_BIT:
            self.usb_enabled = True
            self.events.append({"register": address, "width": size,
                                "value": value,
                                "action": "enable USB clock (legacy CLR write)"})
            return
        if address != self.enable_register or size != 4 or value != self.GPT_BIT:
            raise MmioFault("unverified clock-gate write 0x%08x width=%d value=0x%x" %
                            (address, size, value))
        self.gpt_enabled = True
        self.events.append({"register": address, "width": size, "value": value,
                            "action": "enable GPT clock"})


class Gpt:
    """GPT register subset used by the Linux time init sequence.

    Time progression is an explicit accelerated virtual profile, not a
    physical frequency model. GPT1 prescaler/reset begins at assumed zero.
    """

    base = 0xA00C0000
    size = 0x1000

    def __init__(self, clock_gate, cirq, instructions_per_tick=10000):
        self.clock_gate = clock_gate
        self.cirq = cirq
        self.instructions_per_tick = instructions_per_tick
        self.instruction_remainder = 0
        self.gpt1_con = 0
        self.gpt1_dat = 0
        self.gpt1_status = 0
        self.gpt1_prescaler = 0
        self.gpt4_con = 0
        self.gpt4_dat = 0
        self.events = []
        self.timer_events = 0

    def read(self, address, size):
        if size != 4 or not self.clock_gate.gpt_enabled:
            raise MmioFault("GPT read requires 32-bit access and enabled clock: "
                            "0x%08x width=%d" % (address, size))
        offset = address - self.base
        registers = {0x00: self.gpt1_con, 0x04: self.gpt1_dat,
                     0x10: self.gpt1_status, 0x14: self.gpt1_prescaler,
                     0x28: self.gpt4_con, 0x2c: self.gpt4_dat}
        if offset not in registers:
            raise MmioFault("unknown GPT read 0x%08x" % address)
        value = registers[offset]
        if offset == 0x10:
            # The project timer audit records status reads consuming pending
            # bits for this GPT path; no other write-to-clear behavior used.
            self.gpt1_status = 0
        return value

    def write(self, address, size, value):
        if size != 4 or not self.clock_gate.gpt_enabled:
            raise MmioFault("GPT write requires 32-bit access and enabled clock: "
                            "0x%08x width=%d" % (address, size))
        offset = address - self.base
        if offset == 0x00:
            self.gpt1_con = value
        elif offset == 0x04:
            self.gpt1_dat = value
        elif offset == 0x10:
            # Linux only reads status in this configuration; do not invent a
            # status-clear side effect for unobserved writes.
            raise MmioFault("GPT1 status writes are not modelled")
        elif offset == 0x14:
            self.gpt1_prescaler = value
        elif offset == 0x28:
            if value & ~1:
                raise MmioFault("unverified GPT4 control bits 0x%x" % value)
            self.gpt4_con = value
        elif offset == 0x2c:
            raise MmioFault("GPT4 counter writes are not modelled")
        else:
            raise MmioFault("unknown GPT write 0x%08x" % address)
        self.events.append({"register": address, "width": size, "value": value,
                            "action": "write"})

    def advance_instruction(self):
        if not self.clock_gate.gpt_enabled or not self.gpt4_con & 1:
            return
        self.instruction_remainder += 1
        if self.instruction_remainder < self.instructions_per_tick:
            return
        self.instruction_remainder = 0
        self.gpt4_dat = (self.gpt4_dat + 260410) & 0xffffffff
        if (self.gpt1_con & 0xc000) == 0xc000 and self.gpt1_dat:
            self.gpt1_status |= 1
            self.timer_events += 1
            self.cirq.raise_irq(0x17)


class MmioBus:
    def __init__(self, devices=()):
        self.devices = list(devices)
        self.fault = None

    def _device_for(self, address, size):
        for device in self.devices:
            if device.base <= address and address + size <= device.base + device.size:
                return device
        raise MmioFault("unmapped MMIO 0x%08x width=%d" % (address, size))

    def read(self, address, size):
        return self._device_for(address, size).read(address, size)

    def write(self, address, size, value):
        self._device_for(address, size).write(address, size, value)

    def map_unicorn(self, uc, on_fault):
        for device in self.devices:
            def read_cb(_uc, offset, size, item):
                try:
                    return self.read(item.base + offset, size)
                except MmioFault as exc:
                    on_fault(str(exc))
                    return 0

            def write_cb(_uc, offset, size, value, item):
                try:
                    self.write(item.base + offset, size, value)
                except MmioFault as exc:
                    on_fault(str(exc))

            uc.mmio_map(device.base, device.size, read_cb, device, write_cb, device)
