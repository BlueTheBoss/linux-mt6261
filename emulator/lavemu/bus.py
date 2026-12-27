"""Sparse, strict MMIO models for LavEmu."""

import hashlib


class MmioFault(ValueError):
    pass


class BootMemorySetup:
    """Loader-written cache/remap registers consumed by the SYSRAM stage.

    Values are seeded from tools/mt6261/lavos_boot.py:setup_args, not claimed
    as silicon reset values. The model deliberately supports only the access
    widths used by that loader and the stage.
    """

    base = 0xA0510000
    size = 0x00021000  # Unicorn maps MMIO regions on page boundaries.
    EMI_REMAP = 0xA0510000
    CACHE_CON = 0xA0530000
    CACHE_OP = 0xA0530004

    def __init__(self, cache_con=0x010c, emi_remap=3, cache_model=None):
        self.values = {self.CACHE_CON: cache_con, self.EMI_REMAP: emi_remap}
        self.cache_model = cache_model
        self.events = []

    def read(self, address, size):
        if self.cache_model is not None and address in (self.CACHE_CON, self.cache_model.CACHE_EN):
            try:
                return self.cache_model.reg_read(address, size)
            except Exception as exc:
                raise MmioFault(str(exc)) from exc
        if size != 2 or address not in self.values:
            raise MmioFault("unmodelled boot setup read 0x%08x width=%d" %
                            (address, size))
        value = self.values[address]
        self.events.append({"operation": "read", "address": address,
                            "width": size, "value": value})
        return value

    def write(self, address, size, value):
        if self.cache_model is not None and address in (
            self.CACHE_CON, self.CACHE_OP, self.cache_model.CACHE_EN
        ):
            try:
                self.cache_model.reg_write(address, size, value)
            except Exception as exc:
                raise MmioFault(str(exc)) from exc
            if address == self.CACHE_CON:
                self.values[self.CACHE_CON] = value & 0xffff
            self.events.append({"operation": "write", "address": address,
                                "width": size, "value": value})
            return
        if address == self.CACHE_OP and size == 4 and value == 3:
            # Documented cold-boot cache invalidate/clear (start.S:69-70).
            self.events.append({"operation": "write", "address": address,
                                "width": size, "value": value})
            return
        if size != 2 or address not in self.values:
            raise MmioFault("unmodelled boot setup write 0x%08x width=%d" %
                            (address, size))
        self.values[address] = value & 0xffff
        self.events.append({"operation": "write", "address": address,
                            "width": size, "value": value & 0xffff})


class KeypadGpio:
    """Synthetic reset profile for the exact GPIO fields touched by Linux KPD."""

    base = 0xA0020000
    size = 0x1000

    def __init__(self, lcd_enabled=False, strap_high=False):
        self.registers = {}
        self.events = []
        self.lcd_enabled = lcd_enabled
        self.strap_high = strap_high
        offsets = (0x0100, 0x0500, 0x0a00, 0x0c10, 0x0c20,
                   0x0c30, 0x0c40)
        if lcd_enabled:
            offsets += (0x0000, 0x0010, 0x0018, 0x0410, 0x0110, 0x0200, 0x0210,
                        0x0300, 0x0310, 0x0500, 0x0510, 0x0810,
                        0x0a10, 0x0b00, 0x0b10, 0x0b20, 0x0b30,
                        0x0c00, 0x0c50, 0x0c60)
        self.allowed = {self.base + offset for offset in offsets}

    def read(self, address, size):
        if size != 4 or address not in self.allowed:
            raise MmioFault("unmodelled keypad GPIO read 0x%08x width=%d" %
                            (address, size))
        if address == self.base + 0x018:
            raise MmioFault("GPIO DIR_CLR is write-only in this fixture")
        if address == self.base + 0x410:
            if (self.registers.get(self.base + 0xc50, 0) >> 28 or
                    self.registers.get(self.base + 0x010, 0) & (1 << 15)):
                raise MmioFault("GPIO47 strap read before input setup")
            value = int(self.strap_high) << 15
        else:
            value = self.registers.get(address, 0)
        self.events.append({"operation": "read", "address": address,
                            "width": size, "value": value})
        return value

    def write(self, address, size, value):
        if size != 4 or address not in self.allowed:
            raise MmioFault("unmodelled keypad GPIO write 0x%08x width=%d" %
                            (address, size))
        value &= 0xffffffff
        if self.lcd_enabled:
            offset = address - self.base
            if offset == 0x410:
                raise MmioFault("GPIO DIN is read-only")
            if offset == 0x018:
                if value != 1 << 15 or self.base + 0x010 not in self.registers:
                    raise MmioFault("unexpected GPIO47 direction clear")
                self.registers[self.base + 0x010] &= ~value
            expected = {
                # Exact stock board table from the pinned firmware evidence.
                0x0000: 0xA7C00806, 0x0010: 0x0003EEC0,
                0x0200: 0, 0x0210: 0,
                0x0300: 0x04000800, 0x0310: 0x00000800,
                0x0100: 0x0001F7E9, 0x0110: 0x00E0113F,
                0x0500: 0x0001F400, 0x0510: 0x0020113F,
                0x0a00: 0xBC3E0000, 0x0a10: 0x000FE6C0,
                0x0b00: 0, 0x0b10: 0, 0x0b20: 0, 0x0b30: 0,
                0x0c00: 0x00000000, 0x0c10: 0x11111100,
                0x0c20: 0x11111111, 0x0c30: 0x11111111,
                0x0c40: 0x11111111, 0x0c60: 0x00221111,
            }
            if offset in expected and value != expected[offset]:
                raise MmioFault("stock GPIO table mismatch at +0x%x: "
                                "got 0x%08x expected 0x%08x" %
                                (offset, value, expected[offset]))
            if offset == 0x0c50 and value not in (
                    0x11011111, 0x11111111, 0x01111111):
                for pin in range(45, 48):
                    mode = (value >> ((pin & 7) * 4)) & 0xf
                    if mode not in (0, 1):
                        raise MmioFault("unmodelled LCD GPIO%d mode %d" %
                                        (pin, mode))
                raise MmioFault("unmodelled stock GPIO45-47 mode value "
                                "0x%08x" % value)
            if offset == 0x0810 and value & (7 << 8) != (3 << 8):
                raise MmioFault("unmodelled LCD GPIO drive strength")
        self.registers[address] = value
        self.events.append({"operation": "write", "address": address,
                            "width": size, "value": value & 0xffffffff})


class KeypadMatrix:
    """Five active-low KPD words with host-scripted matrix transitions.

    Released=1 and pressed=0 follow the pinned legacy scanner. Initial all-1
    state is an explicit virtual test profile, not a silicon reset claim.
    """

    base = 0xA00D0000
    size = 0x1000

    def __init__(self):
        self.words = [0xffff] * 5
        self.scheduled = []
        self.events = []

    def read(self, address, size):
        offset = address - self.base
        if size != 2 or offset < 4 or offset > 0x14 or offset % 4:
            raise MmioFault("unmodelled keypad read 0x%08x width=%d" %
                            (address, size))
        word = offset // 4 - 1
        value = self.words[word]
        self.events.append({"action": "matrix read", "word": word,
                            "value": value})
        return value

    def write(self, address, size, value):
        raise MmioFault("unmodelled keypad write 0x%08x width=%d" %
                        (address, size))

    def schedule_key(self, word, bit, pressed, instruction):
        if not 0 <= word < 5 or not 0 <= bit < 16:
            raise ValueError("key matrix coordinate outside five 16-bit words")
        self.scheduled.append({"instruction": instruction, "word": word,
                               "bit": bit, "pressed": bool(pressed)})
        self.scheduled.sort(key=lambda item: item["instruction"])

    def advance_instruction(self, instruction):
        while self.scheduled and instruction >= self.scheduled[0]["instruction"]:
            item = self.scheduled.pop(0)
            mask = 1 << item["bit"]
            if item["pressed"]:
                self.words[item["word"]] &= ~mask
            else:
                self.words[item["word"]] |= mask
            self.events.append({"action": "virtual key transition",
                                **item, "value": self.words[item["word"]]})


class PmuKeypadLed:
    """Narrow model of PMU_KPLED_CON0, not a PMU block model."""

    base = 0xA0700000
    size = 0x10000
    register = 0xA0700C80
    VMC_CON0 = 0xA07001C0

    def __init__(self, virtual_reset_value=None, lcd_enabled=False):
        if virtual_reset_value not in (None, 0, 3):
            raise ValueError("unsupported virtual keypad LED reset profile")
        # None preserves fail-closed behavior. Tests may explicitly select a
        # synthetic reset value so a guest LED-class probe can read it.
        self.value = virtual_reset_value
        self.virtual_reset_value = virtual_reset_value
        self.vmc_value = 0  # deterministic virtual profile; hardware reset unknown
        self.lcd_enabled = lcd_enabled
        self.isink = {self.base + offset: 0 for offset in (0xc00, 0xc10, 0xc20)}
        self.events = []

    def read(self, address, size):
        if address == self.VMC_CON0 and size == 2:
            return self.vmc_value
        if self.lcd_enabled and address in self.isink and size == 2:
            value = self.isink[address]
            self.events.append({"register": address, "width": size,
                                "operation": "read", "value": value})
            return value
        if address != self.register or size != 2:
            raise MmioFault("unknown PMU read 0x%08x width=%d" % (address, size))
        if self.value is None:
            raise MmioFault("PMU_KPLED_CON0 reset/read value is unknown")
        self.events.append({"register": address, "width": size,
                            "operation": "read", "value": self.value})
        return self.value

    def write(self, address, size, value):
        if address == self.VMC_CON0 and size == 2 and value in (0, 1):
            self.vmc_value = value
            self.events.append({"register": address, "width": size,
                                "value": value, "action": "synthetic VMC state"})
            return
        if self.lcd_enabled and address in self.isink and size == 2:
            self.isink[address] = value & 0xffff
            self.events.append({"register": address, "width": size,
                                "operation": "write", "value": value & 0xffff,
                                "action": "synthetic LCD ISINK state"})
            return
        if address != self.register or size != 2:
            raise MmioFault("unknown PMU write 0x%08x width=%d" % (address, size))
        if value not in (0, 3):
            raise MmioFault("unverified PMU_KPLED_CON0 value 0x%x" % value)
        self.value = value
        self.events.append({"register": address, "width": size, "value": value,
                            "operation": "write",
                            "indicator": "off" if value == 0 else "on"})


class VirtualRtcRegisters:
    """Explicit synthetic or observed read-only calendar fixture for MT6261 RTC.

    - ``synthetic-valid`` (default): fixed 2024-02-29 12:34:56 test fixture.
    - ``synthetic-progressing``: same valid calendar, advancing one second
      after each stable read-time pair. This checks driver reads without
      claiming an emulated wall-clock rate.
    - ``rtc-001-invalid-month``: replays the 2026-12-26 physical RTC-001
      raw sample (sec=22, min=44, hour=0, day=23, weekday=7, month=0, year=2)
      where seconds advance while month remains zero (-EINVAL).

    Values are not claimed as silicon reset defaults. Only the seven
    source-derived 16-bit current-time offsets are readable.
    """

    base = 0xA0710000
    size = 0x10000
    PROFILES = {
        "synthetic-valid": {
            0x14: 56,  # second
            0x18: 34,  # minute
            0x1c: 12,  # hour
            0x20: 29,  # day of month
            0x24: 4,   # Thursday in Linux's Sunday-zero convention
            0x28: 2,   # month, one-based in the legacy field
            0x2c: 24,  # years since 2000 in the legacy field
        },
        "rtc-001-invalid-month": {
            0x14: 22,  # observed advancing seconds (22 -> 35 -> 48)
            0x18: 44,
            0x1c: 0,
            0x20: 23,
            0x24: 7,   # legacy 1..7 weekday (Sunday via % 7)
            0x28: 0,   # invalid month -> tm_mon = -1 -> -EINVAL
            0x2c: 2,
        },
        "synthetic-progressing": {
            0x14: 56,
            0x18: 34,
            0x1c: 12,
            0x20: 29,
            0x24: 4,
            0x28: 2,
            0x2c: 24,
        },
    }

    def __init__(self, profile="synthetic-valid"):
        if profile not in self.PROFILES:
            raise ValueError("unknown virtual RTC profile: %s" % profile)
        self.profile = profile
        self.values = {self.base + offset: value
                       for offset, value in self.PROFILES[profile].items()}
        self.events = []
        self._second_reads = 0

    def advance_seconds(self, seconds=1):
        """Advance the seconds counter without fabricating a valid month."""
        if seconds < 0:
            raise ValueError("seconds delta must be non-negative")
        addr = self.base + 0x14
        self.values[addr] = (self.values[addr] + seconds) % 60

    def read(self, address, size):
        if size != 2 or address not in self.values:
            raise MmioFault("unmodelled virtual RTC read 0x%08x width=%d" %
                            (address, size))
        value = self.values[address]
        self.events.append({"operation": "read", "address": address,
                            "width": size, "value": value})
        if self.profile == "synthetic-progressing" and address == self.base + 0x14:
            self._second_reads += 1
            if self._second_reads % 2 == 0:
                self.advance_seconds()
        return value

    def write(self, address, size, value):
        raise MmioFault("read-only virtual RTC write 0x%08x width=%d" %
                        (address, size))


class VirtualLcdPanel:
    """Synthetic 128x160 panel behind the documented MT6261 LCD SIF ports.

    Panel ID, command interface and RGB565 writes are an explicit virtual
    fixture derived from the pinned legacy protocol notes. This model does not
    claim silicon reset state, electrical pin behavior, or physical panel
    acceptance. It accepts only register offsets and widths used by the
    isolated early Linux console path.
    """

    base = 0xA0450000
    size = 0x10000
    WIDTH = 128
    HEIGHT = 160
    # LCD-002 returned 0x13c0 twice. This is an observed readback, not
    # a controller identification. Only the explicit replay uses it.
    IDS = {"st7735s": 0x89f0, "gc9106": 0x9108, "lcd-002": 0x13c0}

    def __init__(self, panel="st7735s"):
        if panel not in self.IDS:
            raise ValueError("unsupported virtual LCD panel profile")
        self.panel = panel
        self.panel_id = self.IDS[panel]
        self.registers = {0x18: 0, 0x1c: 0, 0x28: 0, 0x2c: 1}
        self.registers.update({0x04: 0, 0x0c: 0, 0x80: 0})
        self.mmio_read_count = 0
        self.mmio_write_count = 0
        self.mmio_reads_by_offset = {}
        self.mmio_writes_by_offset = {}
        self.commands = []
        self.command_count = 0
        self.data_byte_count = 0
        self.data_read_index = 0
        self.read_id_mode = False
        self.id_dummy_read = False
        self.id_bytes_read = 0
        self.display_on = False
        self.reset_value = 0
        self.window = (0, 0, self.WIDTH - 1, self.HEIGHT - 1)
        self.param_command = None
        self.address_params_open = False
        self.params = bytearray()
        self.ram_write = False
        self.ramwr_pending = False
        self.ramwr_start_step = 0
        self.ramwr_armed = False
        self.ramwr_start_count = 0
        self.pixel_high = None
        self.pixel_count = 0
        self.pixel_overflow = 0
        self.pixel_bytes_written = 0
        self.window_history = []
        self._active_window = None
        self._active_window_hash = None
        self.framebuffer = bytearray(self.WIDTH * self.HEIGHT * 2)
        self.events = []

    def window_history_snapshot(self):
        history = []
        for record in self.window_history:
            result = dict(record)
            if record is self._active_window and self._active_window_hash is not None:
                result["pixel_sha256"] = self._active_window_hash.hexdigest()
            history.append(result)
        return history

    def _event(self, item):
        if len(self.events) < 128:
            self.events.append(item)

    def read(self, address, size):
        offset = address - self.base
        self.mmio_read_count += 1
        key = "0x%04x" % offset
        self.mmio_reads_by_offset[key] = self.mmio_reads_by_offset.get(key, 0) + 1
        if offset == 0x00 and size == 4:
            return 0
        if offset == 0x18 and size == 2:
            return self.registers[0x18]
        if offset in (0x04, 0x0c) and size == 2:
            return self.registers[offset]
        if offset == 0x80 and size == 4:
            return self.registers[0x80]
        if offset == 0x1c and size == 4:
            return self.registers[0x1c]
        if offset == 0x28 and size == 4:
            return self.registers[0x28]
        if offset == 0x2c and size == 4:
            return self.registers[0x2c]
        if offset == 0xf90 and size == 2 and self.read_id_mode:
            self.id_dummy_read = True
            return 0
        if offset == 0xf90 and size == 1 and self.read_id_mode and self.id_dummy_read:
            values = (self.panel_id >> 8, self.panel_id & 0xff)
            if self.data_read_index >= len(values):
                raise MmioFault("virtual LCD panel ID read exceeded two bytes")
            value = values[self.data_read_index]
            self.data_read_index += 1
            self.id_bytes_read += 1
            return value
        raise MmioFault("unmodelled virtual LCD read 0x%08x width=%d" %
                        (address, size))

    def write(self, address, size, value):
        offset = address - self.base
        self.mmio_write_count += 1
        key = "0x%04x" % offset
        self.mmio_writes_by_offset[key] = self.mmio_writes_by_offset.get(key, 0) + 1
        if offset in (0x04, 0x0c, 0x10) and size == 2:
            if offset == 0x0c and value not in (0, 1, 0x8000):
                raise MmioFault("unmodelled LCD_START value 0x%x" % value)
            if offset == 0x10 and value not in (0, 1):
                raise MmioFault("unmodelled LCD_RSTB value 0x%x" % value)
            if offset == 0x10:
                self.reset_value = value
            elif offset == 0x04:
                self.registers[offset] = value & 0xffff
            elif offset == 0x0c:
                self.registers[offset] = value & 0xffff
                if self.ramwr_pending and value == 0:
                    if not (self.registers[0x04] & 1):
                        raise MmioFault("LCD RAMWR start before LCD_INTEN bit 0")
                    if self.registers[0x80] & (1 << 15):
                        raise MmioFault("LCD RAMWR start with ROI bit 15 set")
                    self.ramwr_start_step = 1
                elif self.ramwr_pending and value == 0x8000 and self.ramwr_start_step == 1:
                    self.ramwr_armed = True
                    self.ramwr_pending = False
                    self.ramwr_start_count += 1
                    self.ramwr_start_step = 0
                elif value not in (0, 1):
                    self.ramwr_start_step = 0
            self._event({"operation": "register-write", "offset": offset,
                         "width": size, "value": value})
            return
        if offset == 0x18 and size == 2:
            self.registers[offset] = value & 0xffff
            return
        if offset in (0x1c, 0x28, 0x2c) and size == 4:
            self.registers[offset] = value & 0xffffffff
            return
        if offset == 0x80 and size == 4:
            self.registers[offset] = value & 0xffffffff
            return
        if offset in (0x50, 0x54, 0x240) and size == 4 and value == 0:
            return
        if offset == 0xf80 and size == 1:
            if self.registers[0x1c] == 0:
                raise MmioFault("LCD SIF command before timing configuration")
            if self.param_command is not None:
                raise MmioFault("LCD command interrupted an incomplete address window")
            if self.ram_write and self.pixel_high is not None:
                raise MmioFault("LCD command interrupted a partial RGB565 pixel")
            if self.ram_write and value != 0x3c:
                if self._active_window is not None and self._active_window_hash is not None:
                    self._active_window["pixel_sha256"] = self._active_window_hash.hexdigest()
                self._active_window = None
                self._active_window_hash = None
            self.command_count += 1
            if len(self.commands) < 512:
                self.commands.append(value)
            self.param_command = value if value in (0x2a, 0x2b) else None
            self.address_params_open = value in (0x2a, 0x2b)
            self.params.clear()
            self.read_id_mode = value == 0x04
            self.id_dummy_read = False
            self.data_read_index = 0
            if value == 0x2c:
                self.ram_write = True
                self.pixel_high = None
                self.pixel_count = 0
                self.ramwr_pending = True
                self.ramwr_start_step = 0
                self.ramwr_armed = False
                x0, y0, x1, y1 = self.window
                self._active_window = {
                    "window": [x0, y0, x1, y1],
                    "expected_pixels": (x1 - x0 + 1) * (y1 - y0 + 1),
                    "pixel_count": 0,
                }
                self.window_history.append(self._active_window)
                self._active_window_hash = hashlib.sha256()
            elif value != 0x3c:
                self.ram_write = False
                self.pixel_high = None
            if value == 0x29:
                self.display_on = True
            elif value == 0x28:
                self.display_on = False
            self._event({"operation": "command", "value": value})
            return
        if offset == 0xf90 and size == 1:
            self.data_byte_count += 1
            if self.address_params_open and self.param_command is None:
                raise MmioFault("extra LCD address-window parameter byte")
            if self.param_command is not None:
                self.params.append(value & 0xff)
                if len(self.params) == 4:
                    first = (self.params[0] << 8) | self.params[1]
                    last = (self.params[2] << 8) | self.params[3]
                    x0, y0, x1, y1 = self.window
                    if self.param_command == 0x2a:
                        x0, x1 = first, last
                    else:
                        y0, y1 = first, last
                    horizontal = self.param_command == 0x2a
                    limit = self.WIDTH if horizontal else self.HEIGHT
                    if first > last or last >= limit:
                        raise MmioFault("virtual LCD address window is invalid")
                    self.window = (x0, y0, x1, y1)
                    self.param_command = None
            elif self.ram_write:
                if not self.ramwr_armed:
                    raise MmioFault("LCD pixel data before stock RAMWR start sequence")
                if self.pixel_high is None:
                    self.pixel_high = value & 0xff
                else:
                    self._store_pixel((self.pixel_high << 8) | (value & 0xff))
                    self.pixel_high = None
            return
        raise MmioFault("unmodelled virtual LCD write 0x%08x width=%d value=0x%x" %
                        (address, size, value))

    def _store_pixel(self, rgb565):
        x0, y0, x1, y1 = self.window
        width, height = x1 - x0 + 1, y1 - y0 + 1
        if (width <= 0 or height <= 0 or x0 < 0 or y0 < 0 or
                x1 >= self.WIDTH or y1 >= self.HEIGHT):
            raise MmioFault("virtual LCD window outside 128x160 panel")
        if self.pixel_count >= width * height:
            self.pixel_overflow += 1
            raise MmioFault("virtual LCD pixel stream exceeded selected window")
        index = ((y0 + self.pixel_count // width) * self.WIDTH +
                 x0 + self.pixel_count % width) * 2
        self.framebuffer[index:index + 2] = bytes((rgb565 >> 8, rgb565 & 0xff))
        self.pixel_count += 1
        self.pixel_bytes_written += 2
        if self._active_window is not None:
            packed = bytes((rgb565 >> 8, rgb565 & 0xff))
            self._active_window["pixel_count"] += 1
            self._active_window_hash.update(packed)

    def framebuffer_sha256(self):
        import hashlib
        return hashlib.sha256(self.framebuffer).hexdigest()

    def ppm_bytes(self):
        """Render captured guest RGB565 pixels as a dependency-free P6 image."""
        output = bytearray(self.WIDTH * self.HEIGHT * 3)
        for source in range(0, len(self.framebuffer), 2):
            pixel = (self.framebuffer[source] << 8) | self.framebuffer[source + 1]
            red5 = (pixel >> 11) & 0x1f
            green6 = (pixel >> 5) & 0x3f
            blue5 = pixel & 0x1f
            destination = (source // 2) * 3
            output[destination] = (red5 << 3) | (red5 >> 2)
            output[destination + 1] = (green6 << 2) | (green6 >> 4)
            output[destination + 2] = (blue5 << 3) | (blue5 >> 2)
        header = ("P6\n%d %d\n255\n" % (self.WIDTH, self.HEIGHT)).encode("ascii")
        return header + bytes(output)


class VirtualLcdClock:
    """Synthetic PMU access-clock register used only by LCD guest tests."""

    base = 0xA0730000
    size = 0x1000
    register = base + 0x10

    def __init__(self):
        self.value = 0  # explicit deterministic virtual profile
        self.events = []

    def read(self, address, size):
        if address != self.register or size != 2:
            raise MmioFault("unmodelled LCD PMU clock read 0x%08x width=%d" %
                            (address, size))
        self.events.append({"operation": "read", "address": address,
                            "width": size, "value": self.value})
        return self.value

    def write(self, address, size, value):
        if address != self.register or size != 2:
            raise MmioFault("unmodelled LCD PMU clock write 0x%08x width=%d" %
                            (address, size))
        self.value = value & 0xffff
        self.events.append(self.value)


class UpllCon0:
    """Single UPLL_CON0 register, with an explicit virtual reset value.

    The pinned legacy header declares 16-bit access (default strict mode).
    Physically verified ``mt6261_usb_dev_*`` kernels use 32-bit
    ``readl``/``writel`` on ``0xA0170140``, enabled via ``allow_word_access``.
    """

    base = 0xA0170000
    size = 0x1000
    register = base + 0x140

    def __init__(self, allow_word_access=False):
        # Zero is only the deterministic emulator reset profile, not silicon
        # reset evidence. The modeled Linux path reads then sets bit zero.
        self.value = 0
        self.allow_word_access = allow_word_access
        self.events = []

    def _width_ok(self, size):
        return size == 2 or (self.allow_word_access and size == 4)

    def read(self, address, size):
        if address != self.register or not self._width_ok(size):
            raise MmioFault("unmodelled PLL read 0x%08x width=%d" %
                            (address, size))
        return self.value

    def write(self, address, size, value):
        if address != self.register or not self._width_ok(size) or value not in (0, 1):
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


class ScriptedUsbDevice(UsbDeviceControl):
    """Scripted USB host exercising the guest UDC's EP0 enumeration path."""

    EXPECTED_HELP = (b"Commands: help uname meminfo interrupts uptime dmesg "
                     b"rtc ledon ledoff txprobe keys")
    EXPECTED_HELP_FB_SUFFIX = (
        b"\r\nFramebuffer: fbr fbg fbb fbk fbw fbt (full RGB565 frame)")
    SERIAL_COMMANDS = (b"help\n", b"txprobe\n", b"txprobe\n", b"txprobe\n")
    SERIAL_RESPONSES = (EXPECTED_HELP, b"A" * 64 + b"B" * 48,
                        b"A" * 64 + b"B" * 48, b"A" * 64 + b"B" * 48)
    LED_COMMANDS = (b"help\n", b"ledon\n", b"ledoff\n")
    LED_RESPONSES = (EXPECTED_HELP, b"Keypad LED on requested.",
                     b"Keypad LED off requested.")
    RTC_COMMANDS = (b"help\n", b"rtc\n", b"rtc\n")
    RTC_RESPONSE = (b"rtc_time\t: 12:34:56\r\n"
                    b"rtc_date\t: 2024-02-29\r\n"
                    b"24hr\t\t: yes\r\n")
    MEMORY_COMMANDS = (b"help\n", b"uptime\n", b"meminfo\n", b"uptime\n")
    ROOTFS_COMMANDS = (b"rootfs\n",)
    ROOTFS_RESPONSE = (
        b"root=/ source=/dev/mmcblk0p1 type=romfs ro=1 f_type=0x7275")
    ROOTFS_APP_COMMANDS = (
        b"rootfs\n", b"exec /bin/echo rootfs-applet-ok\n", b"meminfo\n")
    ROOTFS_APP_RESPONSES = (
        ROOTFS_RESPONSE, b"rootfs-applet-ok\r\nexec exit=0", None)
    ROOTFS_RECOVERY_RESPONSE = (
        b"root=/ source=unconfirmed f_type=0x858458f6")
    HUSH_COMMANDS = (
        b"rootfs\n",
        b"exec /bin/hush\n",
        b"echo HUSH-OK\n",
        b"echo redir-ok > /tmp/h.txt\n",
        b"false; echo rc=$?\n",
        b"exit\n",
        b"cat /tmp/h.txt\n",
        b"meminfo\n",
    )
    HUSH_EXPECTS = (
        (ROOTFS_RESPONSE, b"lavos# "),
        (b"", b"# "),
        (b"HUSH-OK", b"# "),
        (b"", b"# "),
        (b"rc=1", b"# "),
        (b"exec exit=0", b"lavos# "),
        (b"redir-ok", b"lavos# "),
        (None, b"lavos# "),
    )
    KEY_SCAN_PREFIX = b"Key event bytes (16-byte Linux input_event)"
    # Independent virtual stimulus/oracle table based on the pinned legacy
    # keypad bit map and Linux input-event-codes.h values.
    KEYPAD_SCRIPT = (
        (3, 7, 59), (2, 14, 60), (4, 3, 103), (0, 7, 108),
        (2, 5, 105), (3, 4, 106), (1, 6, 352), (3, 1, 231),
        (4, 6, 11), (1, 3, 2), (1, 9, 3), (1, 0, 4), (0, 4, 5),
        (0, 10, 6), (0, 1, 7), (2, 2, 8), (2, 8, 9), (1, 15, 10),
        (4, 0, 55), (3, 13, 523),
    )

    SETUPS = (
        bytes((0x80, 0x06, 0, 1, 0, 0, 18, 0)),
        bytes((0x00, 0x05, 1, 0, 0, 0, 0, 0)),
        bytes((0x80, 0x06, 0, 2, 0, 0, 64, 0)),
        bytes((0x00, 0x09, 1, 0, 0, 0, 0, 0)),
        bytes((0x80, 0x08, 0, 0, 0, 0, 1, 0)),
    )

    def __init__(self, host_enumerate=False, host_serial=False,
                 host_keypad=False, host_led=False, host_rtc=False,
                 host_memory=False, host_rootfs=False, host_recovery=False,
                 host_rootfs_apps=False, host_hush=False,
                 host_serial_race=False,
                 host_commands=None, host_responses=None,
                 ep1_irq_delay=512, reset_recovery_instructions=10000):
        super().__init__(host_reset=True)
        self.host_serial = (host_serial or bool(host_commands) or host_led or host_rtc or host_memory or host_rootfs or
                            host_rootfs_apps or host_hush or
                            host_recovery or
                            host_serial_race)
        self.host_serial_race = host_serial_race
        if (not isinstance(reset_recovery_instructions, int) or
                reset_recovery_instructions <= 0):
            raise ValueError("USB reset recovery interval must be positive")
        self.reset_recovery_instructions = reset_recovery_instructions
        # Synthetic completion/IRQ separation makes the TXPKTRDY-clear window
        # reproducible; it is not a measurement of silicon latency.
        if not isinstance(ep1_irq_delay, int) or ep1_irq_delay < 0:
            raise ValueError("EP1 completion IRQ delay must be a nonnegative integer")
        self.ep1_irq_delay = ep1_irq_delay if host_serial_race else 0
        self.ep1_irq_due = None
        self.host_keypad = host_keypad
        self.host_led = host_led
        self.host_rtc = host_rtc
        self.host_memory = host_memory or host_rootfs_apps or host_hush
        self.host_rootfs = host_rootfs or host_rootfs_apps or host_recovery or host_hush
        self.host_hush = host_hush
        self.host_recovery = host_recovery
        if (host_commands is None) != (host_responses is None):
            raise ValueError("scripted host commands and responses must be paired")
        if host_commands is not None:
            if (not host_commands or len(host_commands) != len(host_responses) or
                    any(not isinstance(command, bytes) or not command.endswith(b"\n")
                        for command in host_commands) or
                    any(not isinstance(response, bytes) or not response
                        for response in host_responses)):
                raise ValueError("invalid scripted serial command/response list")
            self.host_commands = list(host_commands)
            self.host_responses_expected = list(host_responses)
            self.host_rootfs = True
        else:
            self.host_commands = None
            self.host_responses_expected = None
        self.host_enumerate = host_enumerate or self.host_serial
        if self.host_commands is not None:
            commands, responses = self.host_commands, self.host_responses_expected
        elif host_led:
            commands, responses = self.LED_COMMANDS, self.LED_RESPONSES
        elif host_rtc:
            commands = self.RTC_COMMANDS
            responses = (self.EXPECTED_HELP, self.RTC_RESPONSE, self.RTC_RESPONSE)
        elif host_memory:
            commands = self.MEMORY_COMMANDS
            responses = (self.EXPECTED_HELP, None, None, None)
        elif host_hush:
            commands = self.HUSH_COMMANDS
            responses = tuple(exp for exp, _ in self.HUSH_EXPECTS)
        elif host_rootfs_apps:
            commands, responses = self.ROOTFS_APP_COMMANDS, self.ROOTFS_APP_RESPONSES
        elif host_rootfs:
            commands = self.ROOTFS_COMMANDS
            responses = (self.ROOTFS_RESPONSE,)
        elif host_recovery:
            commands = self.ROOTFS_COMMANDS
            responses = (self.ROOTFS_RECOVERY_RESPONSE,)
        else:
            commands, responses = self.SERIAL_COMMANDS, self.SERIAL_RESPONSES
        self.serial_commands = list(commands)
        self.serial_responses = list(responses)
        if host_keypad:
            self.serial_commands.append(b"keys\n")
            self.serial_responses.append(None)
        self.keypad = None
        self.host_action = None
        self.host_due = None
        self.index = 0
        self.tx_irq = 0
        self.rx_irq = 0
        self.tx_enable = 0
        self.rx_enable = 0
        self.ep0_csr = 0
        self.ep0_count = 0
        self.ep0_rx = bytearray()
        self.ep0_tx = bytearray()
        self.ep0_packet = b""
        self.ep0_final = False
        self.ep0_setup = None
        self.ep0_response = bytearray()
        self.host_step = 0
        self.host_responses = []
        self.await_irq_eoi = None
        self.enum_complete = False
        self.configuration = 0
        self.ep1_mode_in = False
        self.ep1_in_csr = 0
        self.ep1_out_csr = 0
        self.ep1_in_fifo = bytearray()
        self.ep1_out_fifo = bytearray()
        self.ep1_count = 0
        self.host_ep1_in_packets = []
        self.host_ep1_out_payloads = []
        self.host_ep1_out_packets = []
        self.host_command_index = 0
        self.host_command_offset = 0
        self.ep1_out_consumed = bytearray()
        self.serial_test_complete = False
        self.serial_verified_commands = 0
        self.serial_scan_offset = 0
        self.serial_integrity_errors = []
        self.serial_meminfo = []
        self.serial_uptime = []

    def attach_keypad(self, keypad):
        self.keypad = keypad

    def _schedule(self, action, delay=2048):
        self.host_action = action
        self.host_due = self.instruction + delay

    def _inject_irq(self):
        if self.cirq:
            self.cirq.raise_irq(25)

    def _inject_setup(self):
        if self.host_step >= len(self.SETUPS):
            return
        self.ep0_setup = self.SETUPS[self.host_step]
        self.ep0_response.clear()
        self.ep0_rx = bytearray(self.ep0_setup)
        self.ep0_count = 8
        self.ep0_csr |= 1
        self.tx_irq |= 1
        self.events.append({"action": "virtual host SETUP",
                            "step": self.host_step,
                            "packet": self.ep0_setup.hex(),
                            "instruction": self.instruction})
        self._inject_irq()

    def _validate_response(self):
        if self.ep0_setup is None:
            self.events.append({"action": "ignored EP0 completion without active SETUP",
                                "instruction": self.instruction})
            return
        request = self.ep0_setup[1]
        data = bytes(self.ep0_response)
        valid = False
        check = ""
        if request == 0x06 and self.ep0_setup[3] == 1:
            valid = (len(data) == 18 and data[1] == 1 and
                     int.from_bytes(data[8:10], "little") == 0x0525 and
                     int.from_bytes(data[10:12], "little") == 0xa4a6)
            check = "Linux gadget device descriptor identity"
        elif request == 0x06 and self.ep0_setup[3] == 2:
            valid = (len(data) >= 9 and data[1] == 2 and
                     int.from_bytes(data[2:4], "little") == len(data))
            check = "configuration descriptor length"
        elif request == 0x08:
            valid = data == b"\x01"
            check = "GET_CONFIGURATION response"
        elif request == 0x05:
            valid = self.address == self.ep0_setup[2]
            check = "SET_ADDRESS applied after status IN"
        elif request == 0x09:
            valid = self.configuration == self.ep0_setup[2] == 1
            check = "SET_CONFIGURATION applied after status IN"
        result = {"step": self.host_step, "request": request,
                  "setup": self.ep0_setup.hex(), "data": data.hex(),
                  "valid": valid, "check": check}
        self.host_responses.append(result)
        self.events.append({"action": "virtual host control result",
                            **result, "instruction": self.instruction})
        self.host_step += 1
        if self.host_step == len(self.SETUPS):
            self.enum_complete = all(item["valid"] for item in self.host_responses)
        else:
            self._schedule("setup")

    def advance_instruction(self, instruction):
        self.instruction = instruction
        if self.ep1_irq_due is not None and instruction >= self.ep1_irq_due:
            self.ep1_irq_due = None
            self._inject_irq()
            self.events.append({"action": "delayed virtual EP1 completion IRQ",
                                "instruction": instruction})
        if self.host_due is None or instruction < self.host_due:
            return
        action = self.host_action
        self.host_due = None
        self.host_action = None
        if action == "bus_reset":
            if self.bus_irq_enable & 4:
                self.bus_status |= 4
                self._inject_irq()
                self.events.append({"action": "virtual host bus reset",
                                    "instruction": instruction})
        elif action == "setup":
            self._inject_setup()
        elif action == "ep0_ack":
            self.ep0_response.extend(self.ep0_packet)
            self.ep0_csr &= ~2
            if self.ep0_setup and self.ep0_setup[1] == 0x09:
                self.configuration = self.ep0_setup[2]
            self.tx_irq |= 1
            self._inject_irq()
            self.await_irq_eoi = "ep0_ack"
            self.events.append({"action": "virtual host EP0 IN ACK",
                                "bytes": len(self.ep0_packet),
                                "final": self.ep0_final,
                                "instruction": instruction})
            if not self.ep0_final:
                self.ep0_tx.clear()
        elif action == "status_out":
            self.ep0_count = 0
            self.ep0_csr |= 1
            self.tx_irq |= 1
            self._inject_irq()
            self.await_irq_eoi = "status_out"
        elif action == "ep1_out":
            if self.host_commands is not None:
                command = self.serial_commands[self.host_command_index]
                start = self.host_command_offset
                payload = command[start:start + 64]
                self.host_command_offset += len(payload)
                self.host_ep1_out_packets.append(payload)
                if self.host_command_offset == len(command):
                    self.host_ep1_out_payloads.append(command)
                    self.host_command_index += 1
                    self.host_command_offset = 0
                else:
                    self._schedule("ep1_out", 2048)
            else:
                payload = self.serial_commands[len(self.host_ep1_out_payloads)]
                self.host_ep1_out_payloads.append(payload)
                self.host_ep1_out_packets.append(payload)
            self.ep1_out_fifo.extend(payload)
            self.ep1_count = len(payload)
            self.ep1_out_csr |= 1
            self.rx_irq |= 2
            self._inject_irq()
            self.events.append({"action": "virtual host EP1 OUT",
                                "bytes": len(payload),
                                "payload_hex": payload.hex(),
                                "instruction": instruction})
            if payload == b"keys\n" and self.keypad:
                for index, (word, bit, _code) in enumerate(self.KEYPAD_SCRIPT):
                    pressed_at = instruction + 50_000 + index * 250_000
                    self.keypad.schedule_key(word, bit, True, pressed_at)
                    self.keypad.schedule_key(word, bit, False, pressed_at + 150_000)
        elif action == "ep1_ack":
            packet = bytes(self.ep1_in_fifo)
            self.host_ep1_in_packets.append(packet)
            self.ep1_in_fifo.clear()
            self.ep1_in_csr &= ~1
            self.tx_irq |= 2
            if self.ep1_irq_delay:
                self.ep1_irq_due = instruction + self.ep1_irq_delay
            else:
                self._inject_irq()
            self.events.append({"action": "virtual host EP1 IN ACK",
                                "bytes": len(packet),
                                "completion_irq_delay": self.ep1_irq_delay,
                                "payload_hex": packet.hex(),
                                "instruction": instruction})
            self._check_serial_output()

    def on_irq_eoi(self):
        action, self.await_irq_eoi = self.await_irq_eoi, None
        if action == "status_out":
            self._validate_response()
        elif action == "ep0_ack" and self.ep0_final and self.ep0_setup is not None:
            length = self.ep0_setup[6] | self.ep0_setup[7] << 8
            if length:
                self._schedule("status_out")
            else:
                self._validate_response()

    def read(self, address, size):
        if address == self.register and size == 4:
            return self.value
        offset = address - self.base
        if size != 1:
            raise MmioFault("scripted USB register requires byte access: "
                            "0x%08x width=%d" % (address, size))
        if offset == 0x00:
            return self.address
        if offset == 0x02:
            result, self.tx_irq = self.tx_irq, 0
            return result
        if offset == 0x04:
            result, self.rx_irq = self.rx_irq, 0
            return result
        if offset == 0x06:
            result, self.bus_status = self.bus_status, 0
            if result & 4 and self.host_enumerate:
                self._schedule("setup", self.reset_recovery_instructions)
                self.events.append({"action": "virtual USB reset recovery interval",
                                    "instructions": self.reset_recovery_instructions})
            return result
        if offset == 0x07:
            return self.tx_enable
        if offset == 0x09:
            return self.rx_enable
        if offset == 0x0b:
            return self.bus_irq_enable
        if offset == 0x0e:
            return self.index
        if offset == 0x11:
            if self.index == 0:
                return self.ep0_csr
            return self.ep1_in_csr if self.ep1_mode_in else 0
        if offset == 0x12 and self.index == 1:
            return 0x20 if self.ep1_mode_in else 0
        if offset == 0x14 and self.index == 1:
            return self.ep1_out_csr
        if offset == 0x16:
            return self.ep0_count if self.index == 0 else self.ep1_count & 0xff
        if offset == 0x17:
            return 0 if self.index == 0 else (self.ep1_count >> 8) & 3
        if offset == 0x20 and self.index == 0:
            if not self.ep0_rx:
                raise MmioFault("EP0 FIFO read without an OUT packet")
            return self.ep0_rx.pop(0)
        if offset == 0x24 and self.index == 1 and not self.ep1_mode_in:
            if not self.ep1_out_fifo:
                raise MmioFault("EP1 OUT FIFO read without a host packet")
            value = self.ep1_out_fifo.pop(0)
            self.ep1_out_consumed.append(value)
            return value
        raise MmioFault("unmodelled scripted USB read 0x%08x index=%d" %
                        (address, self.index))

    def write(self, address, size, value):
        if address == self.register and size == 4:
            allowed = self.DPPULLUP | self.NULLPKT_FIX
            if value & ~allowed:
                raise MmioFault("unmodelled USB control write value=0x%x" % value)
            previous = self.value
            self.value = value
            if value & self.DPPULLUP and not previous & self.DPPULLUP:
                self._schedule("bus_reset", 64)
            self.events.append({"register": address, "width": size,
                                "value": value,
                                "pullup": bool(value & self.DPPULLUP)})
            return
        offset = address - self.base
        if size != 1:
            raise MmioFault("scripted USB register requires byte access: "
                            "0x%08x width=%d" % (address, size))
        if offset == 0x00:
            self.address = value & 0x7f
        elif offset == 0x01:
            self.registers[offset] = value
        elif offset == 0x07:
            self.tx_enable = value
        elif offset == 0x09:
            self.rx_enable = value
        elif offset == 0x0b:
            self.bus_irq_enable = value
        elif offset == 0x0e:
            if value not in (0, 1):
                raise MmioFault("unmodelled USB endpoint index %d" % value)
            self.index = value
        elif offset == 0x0f:
            if value not in (0, 0x80):
                raise MmioFault("unmodelled USB reset-control value 0x%x" % value)
        elif offset in (0x10, 0x13):
            self.registers[(self.index, offset)] = value
        elif offset == 0x11 and self.index == 0:
            if value & 0x40:
                self.ep0_csr &= ~1
                self.ep0_rx.clear()
                if (self.ep0_count == 0 and self.host_step < len(self.SETUPS) and
                        self.ep0_setup is not None):
                    self.await_irq_eoi = "status_out"
            if value & 0x80:
                self.ep0_csr &= ~0x10
            if value & 0x20:
                self.ep0_csr |= 4
            if value & 2:
                self.ep0_packet = bytes(self.ep0_tx)
                self.ep0_tx.clear()
                self.ep0_final = bool(value & 8)
                self.ep0_csr = (self.ep0_csr & ~1) | (value & 0x0e)
                if self.host_enumerate:
                    self._schedule("ep0_ack")
        elif offset == 0x11 and self.index == 1 and self.ep1_mode_in:
            if value & 0x40:
                self.ep1_in_csr &= ~1
            if value & 0x88:
                self.ep1_in_csr &= ~1
                self.ep1_in_fifo.clear()
            if value & 1:
                self.ep1_in_csr |= 1
                if self.host_serial:
                    self._schedule("ep1_ack")
        elif offset == 0x12 and self.index == 1:
            if value not in (0, 0x20):
                raise MmioFault("unmodelled EP1 mode value 0x%x" % value)
            self.ep1_mode_in = bool(value & 0x20)
        elif offset == 0x14 and self.index == 1 and not self.ep1_mode_in:
            if value & 0x90:
                self.ep1_out_fifo.clear()
                self.ep1_out_csr &= ~1
        elif offset == 0x15 and self.index == 1:
            self.registers[(1, offset)] = value
        elif offset == 0x20 and self.index == 0:
            self.ep0_tx.append(value & 0xff)
        elif offset == 0x24 and self.index == 1 and self.ep1_mode_in:
            self.ep1_in_fifo.append(value & 0xff)
        else:
            raise MmioFault("unmodelled scripted USB write 0x%08x value=0x%x index=%d" %
                            (address, value, self.index))
        self.events.append({"register": address, "width": size,
                            "value": value, "action": "register write"})

    def _check_serial_output(self):
        if not self.host_serial or self.serial_integrity_errors:
            return
        received = b"".join(self.host_ep1_in_packets)
        normalized = received.replace(b"\r\r\n", b"\r\n")
        if self.serial_scan_offset == 0:
            greeting_text = (b"LavOS shell ready. Type help."
                             if self.host_rootfs else
                             b"LavOS Linux serial ready. Type help.")
            prompt_text = b"lavos# " if self.host_rootfs else b"lavos> "
            greeting = normalized.find(greeting_text)
            prompt = normalized.find(prompt_text, greeting)
            if greeting < 0 or prompt < 0:
                return
            self.serial_scan_offset = prompt + len(prompt_text)
        if (not self.host_ep1_out_payloads and self.rx_enable & 2 and
                self.serial_scan_offset > 0):
            self._schedule("ep1_out", 2048)
            return

        while self.serial_verified_commands < len(self.host_ep1_out_payloads):
            command_index = self.serial_verified_commands
            command = self.serial_commands[command_index]
            expected = self.serial_responses[command_index]
            echo = command.replace(b"\n", b"\r\n")
            if self.host_hush and expected is not None:
                exp_bytes, next_prompt = self.HUSH_EXPECTS[command_index]
                echo_pos = normalized.find(echo, self.serial_scan_offset)
                if echo_pos < 0:
                    return
                search_from = echo_pos + len(echo)
                if exp_bytes:
                    exp_pos = normalized.find(exp_bytes, search_from)
                    if exp_pos < 0:
                        return
                    prompt = normalized.find(next_prompt, exp_pos + len(exp_bytes))
                else:
                    prompt = normalized.find(next_prompt, search_from)
                if prompt < 0:
                    return
                self.serial_scan_offset = prompt + len(next_prompt)
                self.serial_verified_commands += 1
                continue
            if expected is None:
                if self.host_memory:
                    position = normalized.find(echo, self.serial_scan_offset)
                    if position < 0:
                        return
                    prompt_text = b"lavos# " if self.host_rootfs else b"lavos> "
                    prompt = normalized.find(prompt_text, position + len(echo))
                    if prompt < 0:
                        return
                    body = normalized[position + len(echo):prompt].strip()
                    if position != self.serial_scan_offset:
                        self.serial_integrity_errors.append({
                            "command": command.decode("ascii", "replace"),
                            "reason": "unexpected bytes before diagnostic command"})
                        return
                    if command == b"meminfo\n":
                        fields = {}
                        try:
                            for line in body.decode("ascii").splitlines():
                                key, value = line.split(":", 1)
                                fields[key.strip()] = int(value.strip().split()[0])
                            required = ("MemTotal", "MemFree", "MemAvailable",
                                        "Slab", "SUnreclaim", "KernelStack")
                            if any(key not in fields for key in required):
                                raise ValueError("missing required meminfo field")
                            if (not 0 < fields["MemTotal"] <= 4096 or
                                    fields["MemFree"] > fields["MemTotal"] or
                                    fields["MemAvailable"] > fields["MemTotal"]):
                                raise ValueError("meminfo values exceed target RAM bounds")
                        except (ValueError, IndexError) as exc:
                            self.serial_integrity_errors.append({
                                "command": "meminfo", "reason": str(exc),
                                "response": body.decode("ascii", "replace")})
                            return
                        self.serial_meminfo.append(fields)
                    elif command == b"uptime\n":
                        try:
                            values = [float(value) for value in body.split()]
                            if len(values) != 2 or min(values) < 0:
                                raise ValueError("expected two nonnegative uptime values")
                        except ValueError as exc:
                            self.serial_integrity_errors.append({
                                "command": "uptime", "reason": str(exc),
                                "response": body.decode("ascii", "replace")})
                            return
                        self.serial_uptime.append(values[0])
                    else:
                        self.serial_integrity_errors.append({
                            "command": command.decode("ascii", "replace"),
                            "reason": "unsupported dynamic response contract"})
                        return
                    self.serial_scan_offset = prompt + len(prompt_text)
                    self.serial_verified_commands += 1
                    continue
                position = normalized.find(self.KEY_SCAN_PREFIX,
                                           self.serial_scan_offset)
                if position < 0:
                    return
                prompt = normalized.find(b"lavos> ", position)
                if prompt < 0:
                    return
                lines = normalized[position:prompt].splitlines()[1:]
                events = []
                for line in lines:
                    fields = line.strip().split()
                    if len(fields) != 16:
                        continue
                    try:
                        raw = bytes(int(field, 16) for field in fields)
                    except ValueError:
                        continue
                    event_type = int.from_bytes(raw[8:10], "little")
                    code = int.from_bytes(raw[10:12], "little")
                    value = int.from_bytes(raw[12:16], "little")
                    events.append((event_type, code, value))
                expected_events = [
                    event
                    for _word, _bit, code in self.KEYPAD_SCRIPT
                    for value in (1, 0)
                    for event in ((1, code, value), (0, 0, 0))
                ]
                if events != expected_events:
                    self.serial_integrity_errors.append({
                        "command": command.decode("ascii", "replace"),
                        "reason": "key matrix event sequence mismatch",
                        "expected_events": expected_events,
                        "actual_events": events})
                    return
                if normalized[self.serial_scan_offset:position] != echo:
                    self.serial_integrity_errors.append({
                        "command": command.decode("ascii", "replace"),
                        "reason": "unexpected bytes before keypad scan output"})
                    return
                self.serial_scan_offset = prompt + len(b"lavos> ")
                self.serial_verified_commands += 1
                continue
            position = normalized.find(expected,
                                       self.serial_scan_offset + len(echo))
            if position < 0:
                return
            if (self.host_commands is None and
                    normalized[self.serial_scan_offset:position] != echo):
                self.serial_integrity_errors.append({
                    "command": command.decode("ascii", "replace"),
                    "reason": "unexpected bytes before response"})
                return
            prompt_text = b"lavos# " if self.host_rootfs else b"lavos> "
            prompt = normalized.find(prompt_text, position + len(expected))
            if prompt < 0:
                return
            # The diagnostic command loop appends one CRLF to the help text,
            # while txprobe writes its fixed payload without a newline.
            # Integrated framebuffer kernels also print one exact second line.
            terminator = (b"\r\n" if command in
                          (b"help\n", b"ledon\n", b"ledoff\n", b"rootfs\n",
                           b"exec /bin/echo rootfs-applet-ok\n") else b"")
            trailing = normalized[position + len(expected):prompt]
            valid_trailers = (terminator,)
            if command == b"help\n":
                valid_trailers = (terminator,
                                  self.EXPECTED_HELP_FB_SUFFIX + terminator)
            if self.host_commands is not None:
                # Structured LavTest output is intentionally longer than a
                # fixed help/status response. The host-side parser validates
                # every record after the next real shell prompt arrives.
                valid_trailers = (trailing,)
            if trailing not in valid_trailers:
                self.serial_integrity_errors.append({
                    "command": command.decode("ascii", "replace"),
                    "reason": "unexpected bytes between response and prompt",
                    "extra_bytes_hex": trailing.hex()})
                return
            self.serial_scan_offset = prompt + len(prompt_text)
            self.serial_verified_commands += 1

        self.serial_test_complete = (
            self.serial_verified_commands == len(self.serial_commands))
        if (self.serial_verified_commands == len(self.host_ep1_out_payloads) and
                len(self.host_ep1_out_payloads) < len(self.serial_commands) and
                self.rx_enable & 2):
            self._schedule("ep1_out", 2048)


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
        self.usb = None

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
            if (source == 25 and self.usb and
                    hasattr(self.usb, "on_irq_eoi")):
                self.usb.on_irq_eoi()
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
    lcd_clear_register = 0xA0010320
    GPT_BIT = 1 << 2
    USB_BIT = 1 << 2

    def __init__(self, lcd_enabled=False):
        self.gpt_enabled = False  # explicit deterministic virtual reset case
        self.gpt_state_known = False
        self.usb_enabled = False  # virtual reset assumption; silicon unknown
        self.msdc_enabled = False
        self.clk_condd = 0  # synthetic reset profile, not verified silicon state
        self.lcd_enabled = lcd_enabled
        self.iocfg_108 = 0
        self.iocfg_11c = 0
        self.events = []

    def read(self, address, size):
        if self.lcd_enabled and size == 4 and address == 0xA0010108:
            return self.iocfg_108
        if self.lcd_enabled and size == 4 and address == 0xA001011c:
            return self.iocfg_11c
        if address == 0xa001010c and size == 4:
            return self.clk_condd
        if address == 0xA0010308 and size == 4:
            # Only the modeled GPT bit is known; other gate bits are unknown.
            if not self.gpt_state_known:
                raise MmioFault("clock-gate reset state is unknown")
            return 0 if self.gpt_enabled else self.GPT_BIT
        raise MmioFault("unknown clock-gate read 0x%08x width=%d" % (address, size))

    def write(self, address, size, value):
        if (self.lcd_enabled and address == self.lcd_clear_register and
                size == 4 and value == 0x81):
            self.events.append({"register": address, "width": size,
                                "value": value,
                                "action": "synthetic LCD clock gates enabled"})
            return
        if self.lcd_enabled and size == 4 and address == 0xA001011c:
            self.iocfg_11c = value & 0xffffffff
            self.events.append({"register": address, "width": size,
                                "value": self.iocfg_11c,
                                "action": "synthetic LCD IOCFG timing"})
            return
        if address == 0xa001010c and size == 4 and value == (self.clk_condd | 1):
            self.clk_condd = value
            self.events.append({"register": address, "width": size,
                                "value": value, "action": "CLK_CONDD bit 0 set"})
            return
        if address == self.usb_clear_register and size == 4:
            if value == self.USB_BIT:
                self.usb_enabled = True
                action = "enable USB clock (legacy CLR write)"
            elif value == (1 << 3):
                self.msdc_enabled = True
                action = "enable MSDC clock (legacy CLR write)"
            else:
                raise MmioFault("unverified clock-gate CLR value 0x%x" % value)
            self.events.append({"register": address, "width": size,
                                "value": value, "action": action})
            return
        if address != self.enable_register or size != 4 or value != self.GPT_BIT:
            raise MmioFault("unverified clock-gate write 0x%08x width=%d value=0x%x" %
                            (address, size, value))
        self.gpt_enabled = True
        self.gpt_state_known = True
        self.events.append({"register": address, "width": size, "value": value,
                            "action": "enable GPT clock"})


class Gpt:
    """GPT register subset with a coherent virtual GPT1/GPT4 timeline.

    By default, ``instructions_per_tick`` guest instructions equal exactly one
    10 ms virtual tick: ``260,410`` GPT4 ticks (at nominal 26.041 MHz) and one
    GPT1 IRQ deadline. This keeps Linux's clocksource and clockevent aligned so
    ``update_wall_time()`` does not enter a catch-up storm. Time progression is
    still an accelerated virtual profile, not a physical frequency model.

    If ``gpt4_instructions_per_step`` is explicitly supplied, it is treated as
    a synthetic acceleration override; ``coherent_gpt4`` (default ``True``)
    still bounds GPT4 progression by keeping GPT1/GPT4 derived from the same
    instruction clock unless the caller explicitly requests legacy divergence.
    """

    base = 0xA00C0000
    size = 0x1000
    GPT4_TICKS_PER_GPT1_TICK = 260410

    def __init__(self, clock_gate, cirq, instructions_per_tick=10000,
                 gpt4_instructions_per_step=None):
        self.clock_gate = clock_gate
        self.cirq = cirq
        if instructions_per_tick <= 0:
            raise ValueError("instructions_per_tick must be positive")
        self.instructions_per_tick = instructions_per_tick
        self.gpt4_instructions_per_step = gpt4_instructions_per_step
        if (gpt4_instructions_per_step is not None and
                gpt4_instructions_per_step <= 0):
            raise ValueError("GPT4 virtual counter step must be positive")
        self.instruction_remainder = 0
        self.gpt4_frac_remainder = 0
        self.gpt4_instruction_remainder = 0
        self.gpt1_con = 0
        self.gpt1_dat = 0
        self.gpt1_status = 0
        self.gpt1_prescaler = 0
        self.gpt4_con = 0
        self.gpt4_dat = 0
        self.events = []
        self.timer_events = 0

    def _advance_gpt4_coherent(self, count=1):
        # Exact rational step: count * GPT4_TICKS_PER_GPT1_TICK / instructions_per_tick.
        total = self.gpt4_frac_remainder + count * self.GPT4_TICKS_PER_GPT1_TICK
        delta, self.gpt4_frac_remainder = divmod(total, self.instructions_per_tick)
        self.gpt4_dat = (self.gpt4_dat + delta) & 0xffffffff

    def advance_instructions(self, count):
        """Advance coherent GPT1/GPT4 virtual time by ``count`` instructions."""
        if count <= 0 or not self.clock_gate.gpt_enabled or not (self.gpt4_con & 1):
            return
        self.instruction_remainder += count
        if self.gpt4_instructions_per_step is None:
            self._advance_gpt4_coherent(count)
        else:
            self.gpt4_instruction_remainder += count
            steps, self.gpt4_instruction_remainder = divmod(
                self.gpt4_instruction_remainder, self.gpt4_instructions_per_step)
            if steps:
                self.gpt4_dat = (
                    self.gpt4_dat + steps * self.GPT4_TICKS_PER_GPT1_TICK
                ) & 0xffffffff
        ticks, self.instruction_remainder = divmod(
            self.instruction_remainder, self.instructions_per_tick)
        if ticks and (self.gpt1_con & 0xc000) == 0xc000 and self.gpt1_dat:
            self.gpt1_status |= 1
            self.timer_events += ticks
            self.cirq.raise_irq(0x17)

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

    def advance_instruction(self):
        if not self.clock_gate.gpt_enabled or not self.gpt4_con & 1:
            return
        self.instruction_remainder += 1
        if self.gpt4_instructions_per_step is None:
            self._advance_gpt4_coherent()
        else:
            self.gpt4_instruction_remainder += 1
            if self.gpt4_instruction_remainder >= self.gpt4_instructions_per_step:
                self.gpt4_instruction_remainder = 0
                self.gpt4_dat = (self.gpt4_dat + self.GPT4_TICKS_PER_GPT1_TICK) & 0xffffffff
        if self.instruction_remainder >= self.instructions_per_tick:
            self.instruction_remainder = 0
            if (self.gpt1_con & 0xc000) == 0xc000 and self.gpt1_dat:
                self.gpt1_status |= 1
                self.timer_events += 1
                self.cirq.raise_irq(0x17)


class SfiMacPioFixture:
    """Explicit synthetic SFI MAC PIO profile over a disposable NOR image.

    The BROM and pinned DA sources disagree on ready/busy bit positions. The
    caller must select one named source profile; neither is a silicon default.
    Timing is immediate and abstract. XIP memory remains a separate snapshot.
    """

    base = 0xA0140000
    size = 0x1000
    REGISTERS = {0x00, 0x08, 0x10, 0x14}
    GPRAM_OFFSET = 0x800

    STATUS_PROFILES = {
        "brom": {"ready": 1 << 2, "busy": 1 << 1},
        "legacy-da": {"ready": 1 << 1, "busy": 1 << 0},
    }

    def __init__(self, nor, jedec_id, status_profile, page_size, erase_size,
                 gpram_size=160):
        if status_profile not in self.STATUS_PROFILES:
            raise ValueError("SFI status profile must be 'brom' or 'legacy-da'")
        if len(jedec_id) != 3:
            raise ValueError("SFI fixture requires an explicit three-byte JEDEC ID")
        if gpram_size <= 0 or gpram_size > 0x800:
            raise ValueError("SFI GPRAM fixture size is outside the mapped window")
        self.nor = nor
        self.jedec_id = bytes(jedec_id)
        self.status_profile = status_profile
        self.status_bits = self.STATUS_PROFILES[status_profile]
        self.page_size = page_size
        self.erase_size = erase_size
        self.gpram = bytearray(gpram_size)
        self.regs = {offset: 0 for offset in self.REGISTERS}
        self.regs[0x08] = 1 << 8  # synthetic REQ_IDLE indication
        self.mac_ready = False
        self.write_enable = False
        self.events = []

    def read(self, address, size):
        offset = address - self.base
        if self.GPRAM_OFFSET <= offset < self.GPRAM_OFFSET + len(self.gpram):
            if size not in (1, 4) or offset + size > self.GPRAM_OFFSET + len(self.gpram):
                raise MmioFault("SFI GPRAM read has unsupported width or range")
            start = offset - self.GPRAM_OFFSET
            value = int.from_bytes(self.gpram[start:start + size], "little")
        elif size == 4 and offset in self.REGISTERS:
            value = self.regs[offset]
            if offset == 0:
                value &= ~(self.status_bits["ready"] | self.status_bits["busy"])
                if self.mac_ready:
                    value |= self.status_bits["ready"]
            elif offset == 0x08:
                value |= 1 << 8  # synthetic idle, regardless of config fields
        else:
            raise MmioFault("unmodelled SFI read 0x%08x width=%d" %
                            (address, size))
        self.events.append({"action": "read", "register": address,
                            "width": size, "value": value,
                            "profile": self.status_profile})
        return value

    def write(self, address, size, value):
        offset = address - self.base
        if self.GPRAM_OFFSET <= offset < self.GPRAM_OFFSET + len(self.gpram):
            if size != 4 or offset + size > self.GPRAM_OFFSET + len(self.gpram):
                raise MmioFault("SFI GPRAM write requires an in-range 32-bit access")
            start = offset - self.GPRAM_OFFSET
            self.gpram[start:start + size] = (value & 0xffffffff).to_bytes(4, "little")
            self.events.append({"action": "GPRAM write", "register": address,
                                "width": size, "value": value & 0xffffffff})
            return
        if size != 4 or offset not in self.REGISTERS:
            raise MmioFault("unmodelled SFI write 0x%08x width=%d" %
                            (address, size))
        if offset == 0:
            if value & (1 << 4):
                raise MmioFault("SFI QPI/SIO mode is outside this single-line fixture")
            if value & (1 << 2):
                if not value & (1 << 3):
                    raise MmioFault("SFI MAC trigger requires MAC_EN in this fixture")
                self.regs[offset] = value & ~(1 << 2)
                self._trigger()
            else:
                self.regs[offset] = value & 0xffffffff
                self.mac_ready = False
        elif offset in (0x10, 0x14):
            if value > len(self.gpram):
                raise MmioFault("SFI transfer length exceeds explicit GPRAM fixture")
            self.regs[offset] = value
        elif offset == 0x08:
            self.regs[offset] = value & 0xffffffff
        self.events.append({"action": "write", "register": address,
                            "width": size, "value": value & 0xffffffff,
                            "profile": self.status_profile})

    def _trigger(self):
        out_len, in_len = self.regs[0x10], self.regs[0x14]
        if out_len == 0 or out_len + in_len > len(self.gpram):
            raise MmioFault("SFI command has invalid PIO lengths")
        payload = bytes(self.gpram[:out_len])
        opcode = payload[0]
        try:
            response = self._execute(opcode, payload, in_len)
        except (ValueError, IndexError) as exc:
            raise MmioFault("SFI command 0x%02x rejected: %s" % (opcode, exc)) from exc
        if len(response) != in_len:
            raise MmioFault("SFI command response length mismatch")
        self.gpram[out_len:out_len + in_len] = response
        self.mac_ready = True
        self.events.append({"action": "command complete", "opcode": opcode,
                            "out_length": out_len, "in_length": in_len,
                            "profile": self.status_profile})

    def _execute(self, opcode, payload, in_len):
        if opcode == 0x9f and len(payload) == 1:
            return self.jedec_id[:in_len]
        if opcode == 0x05 and len(payload) == 1:
            status = (1 << 1) if self.write_enable else 0
            return bytes([status])[:in_len]
        if opcode == 0x03 and len(payload) == 4:
            address = int.from_bytes(payload[1:4], "big")
            return self.nor.read(address, in_len)
        if opcode == 0x06 and len(payload) == 1 and in_len == 0:
            self.write_enable = True
            return b""
        if opcode == 0x02 and len(payload) >= 4 and in_len == 0:
            if not self.write_enable:
                raise ValueError("page program without WREN")
            address = int.from_bytes(payload[1:4], "big")
            data = payload[4:]
            if len(data) > self.page_size:
                raise ValueError("page program exceeds configured size")
            self.nor.program(address, data)
            self.write_enable = False
            return b""
        if opcode == 0x20 and len(payload) == 4 and in_len == 0:
            if not self.write_enable:
                raise ValueError("sector erase without WREN")
            address = int.from_bytes(payload[1:4], "big")
            self.nor.erase(address, self.erase_size)
            self.write_enable = False
            return b""
        raise ValueError("unsupported opcode/length combination")


class MsdcController:
    """Narrow MSDC0 command-register model supporting verified A3 R2 ordering.

    Register addresses and access widths follow the pinned legacy source and
    MT6261D manual. Physical SD-001C verified R2 ordering is
    ``VERIFIED_A3_R2_ORDER = (3, 2, 1, 0)`` (``RESP3..RESP0``, MSB first).
    Default ``r2_register_order=None`` remains fail-closed for unknown profiles.
    ``condd_reset_asserted`` models the physical SD-001A/B observation that
    ``CLK_CONDD=1`` holds the controller busy/reset so CMD0 times out, while
    ``CLK_CONDD=0`` allows CMD0 to complete with ``CMDRDY=1``.
    """

    base = 0xA0130000
    size = 0x1000
    REGISTERS = {0x00, 0x04, 0x10, 0x14, 0x18, 0x20, 0x24, 0x28, 0x2c,
                 0x30, 0x34, 0x38, 0x3c, 0x40, 0x44, 0x80}
    VERIFIED_A3_R2_ORDER = (3, 2, 1, 0)
    READY = 1 << 0
    TIMEOUT = 1 << 1
    CRCERR = 1 << 2
    FIFO_EMPTY = 1 << 1
    DAT_BLKDONE = 1 << 0
    DAT_TIMEOUT = 1 << 1
    DAT_CRCERR = 1 << 2

    def __init__(self, card=None, r2_register_order=None,
                 condd_reset_asserted=False, data_fault=None,
                 data_fault_opcode=None, data_fault_argument=None,
                 allow_cmd24_write=False):
        from .sdcard import VirtualSdCard
        self.card = card or VirtualSdCard()
        if r2_register_order is not None and sorted(r2_register_order) != [0, 1, 2, 3]:
            raise ValueError("R2 register order must be a permutation of four CID words")
        if data_fault not in (None, "timeout", "crc"):
            raise ValueError("unknown MSDC data fault profile: %r" % (data_fault,))
        if data_fault_opcode is not None and not 0 <= data_fault_opcode <= 63:
            raise ValueError("MSDC data fault opcode must be in range 0..63")
        if data_fault_opcode is not None and data_fault is None:
            raise ValueError("MSDC data fault opcode requires a fault profile")
        if data_fault_argument is not None and not 0 <= data_fault_argument <= 0xffffffff:
            raise ValueError("MSDC data fault argument must be a 32-bit value")
        if data_fault_argument is not None and data_fault is None:
            raise ValueError("MSDC data fault argument requires a fault profile")
        self.r2_register_order = r2_register_order
        self.condd_reset_asserted = bool(condd_reset_asserted)
        self.data_fault = data_fault
        self.data_fault_opcode = data_fault_opcode
        self.data_fault_argument = data_fault_argument
        self.allow_cmd24_write = bool(allow_cmd24_write)
        self.pending_write = None
        self.tx_fifo = []
        self.registers = {offset: 0 for offset in self.REGISTERS}
        self.registers[0x2c] = 0x8003 if self.condd_reset_asserted else 0x8000
        self.command_status = 0
        self.data_status = 0
        self.fifo = []
        self.responses = {0x30 + i * 4: 0 for i in range(4)}
        self.last_r2 = None
        self.enabled = False
        self.events = []

    def read(self, address, size):
        offset = address - self.base
        if size != 4 or offset not in self.REGISTERS:
            raise MmioFault("MSDC0 access requires a declared 32-bit register: "
                            "0x%08x width=%d" % (address, size))
        if offset == 0x40:
            value = self.command_status
            # Legacy code drains command status before each command. This
            # read-consumes behavior is a modeled assumption, not silicon proof.
            self.command_status = 0
        elif offset == 0x04:
            value = self.FIFO_EMPTY if not self.fifo else 0
        elif offset == 0x10:
            if not self.fifo:
                raise MmioFault("MSDC0 FIFO underflow read at 0x%08x" % address)
            value = self.fifo.pop(0)
        elif offset in self.responses:
            if self.last_r2 is not None:
                if self.r2_register_order is None:
                    raise MmioFault("MSDC0 R2 RESP0..3 ordering is unknown")
                word_index = self.r2_register_order[(offset - 0x30) // 4]
                start = word_index * 4
                value = int.from_bytes(self.last_r2[start:start + 4], "big")
            else:
                value = self.responses[offset]
        elif offset == 0x2c:
            value = self.registers[offset]
        elif offset == 0x44:
            value = self.data_status
            self.data_status = 0
        else:
            value = self.registers[offset]
        self.events.append({"action": "read", "register": address,
                            "width": size, "value": value})
        return value

    def write(self, address, size, value):
        offset = address - self.base
        if size != 4 or offset not in self.REGISTERS:
            raise MmioFault("MSDC0 access requires a declared 32-bit register: "
                            "0x%08x width=%d" % (address, size))
        if offset == 0x24:
            if not self.enabled:
                raise MmioFault("MSDC0 command issued before controller enable")
            self._command(value)
        elif offset == 0x00:
            self.registers[offset] = value & 0xffffffff
            if value & 1:
                self.enabled = True
            if value & 2:
                self.enabled = False
        elif offset == 0x10 and self.allow_cmd24_write and self.pending_write is not None:
            self.tx_fifo.append(value & 0xffffffff)
            if len(self.tx_fifo) == 128:
                payload = b"".join(w.to_bytes(4, "little") for w in self.tx_fifo)
                arg = self.pending_write
                self.pending_write = None
                self.tx_fifo = []
                fault_active = (self.data_fault_opcode in (None, 24) and
                                self.data_fault_argument in (None, arg))
                if self.data_fault == "timeout" and fault_active:
                    self.data_status = self.DAT_TIMEOUT
                elif self.data_fault == "crc" and fault_active:
                    self.data_status = self.DAT_CRCERR
                else:
                    self.card.execute(24, arg, data=payload)
                    self.data_status = self.DAT_BLKDONE
        elif offset in self.responses or offset in (0x04, 0x10, 0x2c, 0x40, 0x44):
            raise MmioFault("write to read-only or unmodelled MSDC0 register 0x%08x" % address)
        else:
            self.registers[offset] = value & 0xffffffff
        self.events.append({"action": "write", "register": address,
                            "width": size, "value": value & 0xffffffff})

    def _command(self, command):
        opcode = command & 0x3f
        argument = self.registers[0x28]
        if self.condd_reset_asserted:
            # Mirrors SD-001A physical observation: with CONDD=1, CMD0 enters
            # busy state with SDC_STA=0x8003 and CMDSTA remains 0 (timeout).
            self.last_r2 = None
            self.command_status = 0
            self.events.append({"action": "command", "opcode": opcode,
                                "argument": argument, "command_word": command,
                                "status": 0, "response": None,
                                "condd_reset_asserted": True})
            return
        if opcode == 24:
            if not self.allow_cmd24_write:
                raise MmioFault("MSDC0 CMD24 write disabled in read-only profile")
            self.last_r2 = None
            self.pending_write = argument
            self.tx_fifo = []
            self.command_status = self.READY
            self.responses[0x30] = self.card._r1_status(ready_for_data=True)
            self.events.append({"action": "command", "opcode": opcode,
                                "argument": argument, "command_word": command,
                                "status": self.command_status,
                                "response": "R1"})
            return
        response = self.card.execute(opcode, argument)
        self.last_r2 = None
        if response is None:
            self.command_status = self.TIMEOUT
        elif response.kind == "R2":
            self.last_r2 = response.value
            self.command_status = self.READY
        elif response.kind == "R1+DATA":
            payload = response.value
            if len(payload) % 4 != 0:
                raise MmioFault("MSDC0 data payload must be word-aligned")
            self.command_status = self.READY
            self.responses[0x30] = self.card._r1_status(ready_for_data=True)
            fault_active = (self.data_fault_opcode in (None, opcode) and
                            self.data_fault_argument in (None, argument))
            if self.data_fault == "timeout" and fault_active:
                self.fifo = []
                self.data_status = self.DAT_TIMEOUT
            elif self.data_fault == "crc" and fault_active:
                self.fifo = []
                self.data_status = self.DAT_CRCERR
            else:
                self.fifo = [
                    int.from_bytes(payload[i:i + 4], "little")
                    for i in range(0, len(payload), 4)
                ]
                self.data_status = self.DAT_BLKDONE
        else:
            self.command_status = self.READY
            self.responses[0x30] = (response.value if isinstance(response.value, int)
                                    else 0)
        self.events.append({"action": "command", "opcode": opcode,
                            "argument": argument, "command_word": command,
                            "status": self.command_status,
                            "response": response.kind if response else None})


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
                    return item.read(item.base + offset, size)
                except MmioFault as exc:
                    on_fault(str(exc))
                    return 0

            def write_cb(_uc, offset, size, value, item):
                try:
                    item.write(item.base + offset, size, value)
                except MmioFault as exc:
                    on_fault(str(exc))

            uc.mmio_map(device.base, device.size, read_cb, device, write_cb, device)
