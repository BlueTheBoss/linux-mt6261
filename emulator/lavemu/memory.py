"""Strict guest physical memory map for the MT6261 development machine.

This module models only backing regions. MMIO is deliberately unmapped until
an evidence-backed device model owns an address range.
"""

import json
import os
from pathlib import Path
import stat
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
    def mt6261(cls, nor_image=None, nor_overlay=None,
                nor_erase_size=None, nor_page_size=None):
        """Build sourced regions, optionally snapshotting a virtual NOR image.

        The NOR XIP window is always read-only to the guest. An overlay is
        folded into the initial guest-visible snapshot; guest SFI/MMIO writes
        are not routed back to the host fixture.
        """
        spec_path = Path(__file__).resolve().parents[2] / "docs/hardware/mt6261-spec.json"
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
        regions = []
        nor_region = None
        for item in spec["memory_regions"]:
            # The configured usable Linux span is metadata over PSRAM, not a
            # second overlapping bus region.
            if item["kind"] == "configured_ram_span":
                continue
            region = Region(
                item["name"], int(item["base"], 0), int(item["size"], 0),
                item["kind"] != "nor", True,
                0xff if item["kind"] == "nor" else 0)
            regions.append(region)
            if item["kind"] == "nor":
                nor_region = region
        memory = cls(regions)
        if nor_overlay is not None and nor_image is None:
            raise MemoryFault("NOR overlay requires a base image")
        if nor_image is not None:
            if nor_overlay is None:
                nor_region.data = cls._read_exact_image(nor_image, nor_region.size)
            else:
                if nor_erase_size is None or nor_page_size is None:
                    raise MemoryFault("NOR overlay requires explicit erase and page geometry")
                try:
                    overlay_info = Path(nor_overlay).lstat()
                except OSError as exc:
                    raise MemoryFault("NOR overlay snapshot must already exist: %s" %
                                      exc) from exc
                if not stat.S_ISREG(overlay_info.st_mode):
                    raise MemoryFault("NOR overlay snapshot must be a regular file")
                from .nor import NorError, VirtualNorImage
                try:
                    with VirtualNorImage(nor_image, nor_region.size,
                                         nor_erase_size, nor_page_size,
                                         nor_overlay) as virtual_nor:
                        nor_region.data = bytearray(virtual_nor.read(0, nor_region.size))
                except (NorError, OSError) as exc:
                    raise MemoryFault("cannot snapshot virtual NOR: %s" % exc) from exc
        return memory

    @staticmethod
    def _read_exact_image(path, expected_size):
        flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
        try:
            fd = os.open(path, flags)
        except OSError as exc:
            raise MemoryFault("cannot open NOR image: %s" % exc) from exc
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_size != expected_size:
                raise MemoryFault("NOR image must be a regular file of exactly %d bytes" %
                                  expected_size)
            image = bytearray()
            while len(image) < expected_size:
                chunk = os.read(fd, min(65536, expected_size - len(image)))
                if not chunk:
                    raise MemoryFault("NOR image read ended before declared size")
                image.extend(chunk)
            return image
        finally:
            os.close(fd)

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
