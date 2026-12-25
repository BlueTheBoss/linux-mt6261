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
            active = [source for source in self.pending
                      if not (self.masked & (1 << source))]
            if not active:
                return self.NOIRQ
            return active[0] & self.SOURCE_MASK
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


class GptClockGate:
    """The documented GPT clock-enable write, not a full clock controller."""

    base = 0xA0010000
    size = 0x1000
    enable_register = 0xA0010328
    GPT_BIT = 1 << 2

    def __init__(self):
        self.gpt_enabled = False  # explicit deterministic virtual reset case
        self.events = []

    def read(self, address, size):
        if address == 0xA0010308 and size == 4:
            # Only the modeled GPT bit is known; other gate bits are unknown.
            if not self.events:
                raise MmioFault("clock-gate reset state is unknown")
            return 0 if self.gpt_enabled else self.GPT_BIT
        raise MmioFault("unknown clock-gate read 0x%08x width=%d" % (address, size))

    def write(self, address, size, value):
        if address != self.enable_register or size != 4 or value != self.GPT_BIT:
            raise MmioFault("unverified clock-gate write 0x%08x width=%d value=0x%x" %
                            (address, size, value))
        self.gpt_enabled = True
        self.events.append({"register": address, "width": size, "value": value,
                            "action": "enable GPT clock"})


class Gpt:
    """GPT register subset used by the Linux time init sequence.

    This first revision has no autonomous time progression or IRQ delivery.
    GPT1 prescaler/reset fields begin at a documented-as-assumed virtual zero.
    """

    base = 0xA00C0000
    size = 0x1000

    def __init__(self, clock_gate):
        self.clock_gate = clock_gate
        self.gpt1_con = 0
        self.gpt1_dat = 0
        self.gpt1_status = 0
        self.gpt1_prescaler = 0
        self.gpt4_con = 0
        self.gpt4_dat = 0
        self.events = []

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
        return registers[offset]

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
