"""Strict guest physical memory map for the MT6261 development machine.

This module models only backing regions. MMIO is deliberately unmapped until
an evidence-backed device model owns an address range.
"""

import json
from pathlib import Path
from dataclasses import dataclass, field


class MemoryFault(ValueError):
    """Guest address or access is outside the documented memory map."""


@dataclass
class Region:
    name: str
    base: int
    size: int
    writable: bool
    executable: bool
    fill: int = 0
    data: bytearray = field(init=False, repr=False)

    def __post_init__(self):
        if self.base < 0 or self.size <= 0 or not 0 <= self.fill <= 0xff:
            raise ValueError("invalid memory region")
        self.data = bytearray([self.fill]) * self.size

    @property
    def end(self):
        return self.base + self.size

    def contains(self, address, length):
        return length >= 0 and self.base <= address and address + length <= self.end


class AddressSpace:
    """Target memory regions with overlap and boundary checks."""

    def __init__(self, regions):
        self.regions = sorted(regions, key=lambda region: region.base)
        for left, right in zip(self.regions, self.regions[1:]):
            if left.end > right.base:
                raise ValueError("overlapping guest regions: %s and %s" %
                                 (left.name, right.name))

    @classmethod
    def mt6261(cls):
        """Build physical regions from the checked-in sourced machine spec."""
        spec_path = Path(__file__).resolve().parents[2] / "docs/hardware/mt6261-spec.json"
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
        regions = []
        for item in spec["memory_regions"]:
            # The configured usable Linux span is metadata over PSRAM, not a
            # second overlapping bus region.
            if item["kind"] == "configured_ram_span":
                continue
            regions.append(Region(
                item["name"], int(item["base"], 0), int(item["size"], 0),
                item["kind"] != "nor", True,
                0xff if item["kind"] == "nor" else 0))
        return cls(regions)

    def locate(self, address, length=1):
        if address < 0 or length < 0 or address + length > 0x100000000:
            raise MemoryFault("invalid guest range 0x%x+0x%x" % (address, length))
        for region in self.regions:
            if region.contains(address, length):
                return region, address - region.base
        raise MemoryFault("unmapped guest address 0x%08x (length %d)" %
                          (address, length))

    def read(self, address, length):
        region, offset = self.locate(address, length)
        return bytes(region.data[offset:offset + length])

    def write(self, address, data):
        data = bytes(data)
        region, offset = self.locate(address, len(data))
        if not region.writable:
            raise MemoryFault("write to read-only %s at 0x%08x" %
                              (region.name, address))
        region.data[offset:offset + len(data)] = data

    def describe(self):
        return [(r.name, r.base, r.size, r.writable, r.executable)
                for r in self.regions]
