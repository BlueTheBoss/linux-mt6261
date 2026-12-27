"""Modular source-backed model of MT6261 external AHB cache and static MPU.

Register map provenance:
  - references/re-mt6261/MPU_RESEARCH.md
  - references/re-mt6261/firmware/main.c:3637-3655
  - docs/optimization/AHB_CACHE_REGISTER_MAP.md
  - docs/optimization/MPU_REGISTER_MAP.md

Note: physical cache capacity, line size, associativity, and write-back vs
write-through policy are UNKNOWN on MT6261 silicon. This functional model
tracks line invalidation and stale-visibility faults explicitly so tests can
detect missing CACHE_OP=3 maintenance. It does NOT simulate hardware timing.
"""

from __future__ import annotations

from dataclasses import dataclass


class CacheMpuFault(RuntimeError):
    """Raised on invalid AHB cache/MPU configuration or access."""


@dataclass
class MpuRegion:
    rstart: int = 0
    rend: int = 0

    @property
    def start_addr(self) -> int:
        # Descriptor API encodes low attribute bits (e.g. 0x180) inside RSTART.
        return self.rstart & ~0xFFF

    @property
    def attr(self) -> int:
        return self.rstart & 0xFFF

    def contains(self, address: int) -> bool:
        return self.rend > self.start_addr and self.start_addr <= address < self.rend


class AhbCacheMpuModel:
    """Functional model of MT6261 AHB cache (0xA0530000) and MPU (0xA0540000)."""

    CACHE_CON = 0xA0530000
    CACHE_OP = 0xA0530004
    CACHE_EN = 0xA053002C
    MPU_RSTART_BASE = 0xA0540000
    MPU_REND_BASE = 0xA0540040
    NUM_REGIONS = 16

    def __init__(self, line_size: int = 32):
        if line_size <= 0 or (line_size & (line_size - 1)) != 0:
            raise ValueError("line_size must be a positive power of two")
        self.line_size = line_size
        self.cache_con = 0
        self.cache_en = 0
        self.regions = [MpuRegion() for _ in range(self.NUM_REGIONS)]
        self._lines: dict[int, bytearray] = {}
        self.hits = 0
        self.misses = 0
        self.bypasses = 0
        self.invalidations = 0

    @property
    def enabled(self) -> bool:
        return bool(self.cache_con & 0x01)

    @property
    def mpu_enabled(self) -> bool:
        return bool(self.cache_con & 0x08)

    def _line_base(self, address: int) -> int:
        return address & ~(self.line_size - 1)

    def is_cacheable(self, address: int) -> bool:
        if not self.enabled:
            return False
        for i, region in enumerate(self.regions):
            if (self.cache_en & (1 << i)) and region.contains(address):
                return True
        return False

    def reg_write(self, address: int, size: int, value: int) -> None:
        if address == self.CACHE_CON and size in (2, 4):
            self.cache_con = value & 0xFFFF
            return
        if address == self.CACHE_OP and size == 4:
            if value == 3:
                self._lines.clear()
                self.invalidations += 1
                return
            raise CacheMpuFault("unsupported CACHE_OP value 0x%x" % value)
        if address == self.CACHE_EN and size == 4:
            self.cache_en = value & ((1 << self.NUM_REGIONS) - 1)
            return
        if self.MPU_RSTART_BASE <= address < self.MPU_RSTART_BASE + self.NUM_REGIONS * 4 and size == 4:
            idx = (address - self.MPU_RSTART_BASE) // 4
            self.regions[idx].rstart = value & 0xFFFFFFFF
            return
        if self.MPU_REND_BASE <= address < self.MPU_REND_BASE + self.NUM_REGIONS * 4 and size == 4:
            idx = (address - self.MPU_REND_BASE) // 4
            self.regions[idx].rend = value & 0xFFFFFFFF
            return
        raise CacheMpuFault("invalid AHB cache/MPU write 0x%08x width=%d" % (address, size))

    def read_bytes(self, backing: bytearray, backing_base: int, address: int, length: int) -> bytes:
        if not self.is_cacheable(address):
            self.bypasses += 1
            off = address - backing_base
            return bytes(backing[off:off + length])
        out = bytearray()
        cur = address
        end = address + length
        while cur < end:
            lbase = self._line_base(cur)
            if lbase in self._lines:
                self.hits += 1
                line = self._lines[lbase]
            else:
                self.misses += 1
                off = lbase - backing_base
                line = bytearray(backing[off:off + self.line_size])
                self._lines[lbase] = line
            l_off = cur - lbase
            take = min(self.line_size - l_off, end - cur)
            out.extend(line[l_off:l_off + take])
            cur += take
        return bytes(out)

    def reg_read(self, address: int, size: int) -> int:
        if address == self.CACHE_CON and size in (2, 4):
            return self.cache_con
        if address == self.CACHE_EN and size == 4:
            return self.cache_en
        if self.MPU_RSTART_BASE <= address < self.MPU_RSTART_BASE + self.NUM_REGIONS * 4 and size == 4:
            idx = (address - self.MPU_RSTART_BASE) // 4
            return self.regions[idx].rstart
        if self.MPU_REND_BASE <= address < self.MPU_REND_BASE + self.NUM_REGIONS * 4 and size == 4:
            idx = (address - self.MPU_REND_BASE) // 4
            return self.regions[idx].rend
        raise CacheMpuFault("invalid AHB cache/MPU read 0x%08x width=%d" % (address, size))

    def check_overlap(self) -> list[tuple[int, int]]:
        """Return pairs of active static MPU region indices whose ranges overlap."""
        active = [
            (i, r) for i, r in enumerate(self.regions)
            if r.rend > r.start_addr
        ]
        overlaps: list[tuple[int, int]] = []
        for a in range(len(active)):
            ia, ra = active[a]
            for b in range(a + 1, len(active)):
                ib, rb = active[b]
                if max(ra.start_addr, rb.start_addr) < min(ra.rend, rb.rend):
                    overlaps.append((ia, ib))
        return overlaps

    def write_bytes_through(self, backing: bytearray, backing_base: int, address: int, data: bytes) -> None:
        off = address - backing_base
        backing[off:off + len(data)] = data
        if not self.is_cacheable(address):
            return
        # Update matching resident lines (write-through semantics for CPU stores).
        cur = address
        idx = 0
        end = address + len(data)
        while cur < end:
            lbase = self._line_base(cur)
            l_off = cur - lbase
            take = min(self.line_size - l_off, end - cur)
            if lbase in self._lines:
                self._lines[lbase][l_off:l_off + take] = data[idx:idx + take]
            cur += take
            idx += take


class AhbMpuMmioDevice:
    """MmioBus adapter for the MT6261 static MPU bank at 0xA0540000."""

    base = 0xA0540000
    size = 0x1000

    def __init__(self, model: AhbCacheMpuModel):
        self.model = model

    def read(self, address: int, size: int) -> int:
        from .bus import MmioFault
        try:
            return self.model.reg_read(address, size)
        except CacheMpuFault as exc:
            raise MmioFault(str(exc)) from exc

    def write(self, address: int, size: int, value: int) -> None:
        from .bus import MmioFault
        try:
            self.model.reg_write(address, size, value)
        except CacheMpuFault as exc:
            raise MmioFault(str(exc)) from exc
