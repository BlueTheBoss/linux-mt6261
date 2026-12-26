"""Modeled virtual persistent cold-boot chain over disposable virtual NOR.

Implements Gate G (S2-08, S3-24, S3-25) strictly on disposable regular-file
VirtualNorImage overlays. Never accesses physical NOR, USB, or BootROM.

Every synthetic assumption (GFH container discovery, cold EMI_REMAP/CACHE_CON
prerequisites, NOR slot offsets) is explicitly labeled in the returned report
so modeled BootROM execution is never mistaken for physical silicon proof.
"""

from __future__ import annotations

import hashlib
import struct
import time
import zlib
from pathlib import Path

from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_PC

from .cpu import ArmCpu, CpuFault
from .nor import VirtualNorImage
from .stage_probe import IMAGE_BASE, PACKAGE_BASE, PACKAGE_MAGIC, STAGE_BASE, STATUS_BASE, TRACE_BASE

NOR_CAPACITY = 4 * 1024 * 1024
NOR_ERASE_SIZE = 4096
NOR_PAGE_SIZE = 256

# Candidate virtual slots inside 4 MiB NOR (synthetic layout; NOT certified for physical NOR)
PRIMARY_SLOT_OFFSET = 0x0000A000
PRIMARY_SLOT_MAX = 0x001F0000  # 1,984 KiB (fits 1,599,856 B minimal-recovery + stage + GFH)
RECOVERY_SLOT_OFFSET = 0x00200000
RECOVERY_SLOT_MAX = 0x001B0000  # 1,728 KiB (avoids reported 0x3B0000+ upper/NVRAM region)

LAVOS_GFH_MAGIC = b"LGFH"
LAVOS_GFH_VERSION = 1
GFH_FMT = "<4sHHIIIIIII"
GFH_SIZE = struct.calcsize(GFH_FMT)


class PersistentBootError(RuntimeError):
    """Raised when a virtual GFH container or slot fails validation."""


def build_persistent_image(stage_bytes: bytes, package_bytes: bytes,
                           load_addr: int = PACKAGE_BASE,
                           slot_max: int = PRIMARY_SLOT_MAX) -> bytes:
    """Wrap stage.bin + staged-image.bin in a CRC32-checked synthetic GFH container."""
    if not stage_bytes or not package_bytes:
        raise PersistentBootError("empty stage or package payload")
    if len(package_bytes) < 16:
        raise PersistentBootError("package shorter than 16-byte header")
    magic, img_len, end_addr, _pkg_crc = struct.unpack_from("<4I", package_bytes)
    if magic != PACKAGE_MAGIC or img_len + 16 > len(package_bytes):
        raise PersistentBootError("invalid staged-image.bin header")
    if end_addr <= IMAGE_BASE or end_addr > PACKAGE_BASE:
        raise PersistentBootError("invalid kernel destination bounds")
    if (load_addr & 3) != 0:
        raise PersistentBootError("load address must be 4-byte aligned")
    payload = stage_bytes + package_bytes
    total_len = GFH_SIZE + len(payload)
    if total_len > slot_max:
        raise PersistentBootError(
            f"persistent image {total_len} B exceeds slot limit {slot_max} B"
        )
    crc = zlib.crc32(payload) & 0xFFFFFFFF
    header = struct.pack(
        GFH_FMT,
        LAVOS_GFH_MAGIC,
        LAVOS_GFH_VERSION,
        GFH_SIZE,
        len(stage_bytes),
        len(package_bytes),
        STAGE_BASE,
        load_addr,
        slot_max,
        crc,
        0,
    )
    return header + payload


def parse_and_validate_gfh(nor: VirtualNorImage, offset: int,
                           slot_max: int) -> tuple[bytes, bytes, dict]:
    """Validate synthetic GFH container directly from virtual NOR bytes."""
    if offset < 0 or offset + GFH_SIZE > NOR_CAPACITY or (offset & 3) != 0:
        raise PersistentBootError("slot offset out of bounds or unaligned")
    raw_hdr = nor.read(offset, GFH_SIZE)
    (magic, version, hdr_size, stage_len, pkg_len,
     stage_addr, pkg_addr, max_size, expected_crc, flags) = struct.unpack(GFH_FMT, raw_hdr)
    if magic != LAVOS_GFH_MAGIC:
        raise PersistentBootError("bad GFH magic")
    if version != LAVOS_GFH_VERSION or hdr_size != GFH_SIZE or flags != 0:
        raise PersistentBootError("unsupported GFH version/header/flags")
    if stage_len == 0 or pkg_len < 16 or stage_len > 65536:
        raise PersistentBootError("invalid GFH stage/package length")
    if max_size > slot_max or GFH_SIZE + stage_len + pkg_len > max_size:
        raise PersistentBootError("GFH payload exceeds slot max_size")
    if offset + GFH_SIZE + stage_len + pkg_len > NOR_CAPACITY:
        raise PersistentBootError("GFH payload overflows virtual NOR capacity")
    if stage_addr != STAGE_BASE or pkg_addr != PACKAGE_BASE:
        raise PersistentBootError("unexpected GFH load addresses")
    payload = nor.read(offset + GFH_SIZE, stage_len + pkg_len)
    actual_crc = zlib.crc32(payload) & 0xFFFFFFFF
    if actual_crc != expected_crc:
        raise PersistentBootError(
            f"GFH CRC32 mismatch: expected {expected_crc:08x}, got {actual_crc:08x}"
        )
    stage_bytes = payload[:stage_len]
    package_bytes = payload[stage_len:]
    meta = {
        "slot_offset": offset,
        "stage_bytes": stage_len,
        "package_bytes": pkg_len,
        "stage_addr": hex(stage_addr),
        "package_addr": hex(pkg_addr),
        "crc32": f"{actual_crc:08x}",
        "total_bytes": GFH_SIZE + stage_len + pkg_len,
    }
    return stage_bytes, package_bytes, meta


def install_to_virtual_nor(base_path: Path, overlay_path: Path,
                           slot_offset: int, container: bytes,
                           slot_max: int = PRIMARY_SLOT_MAX,
                           truncate_bytes: int | None = None) -> dict:
    """Install (or simulate interrupted install of) a GFH container into COW overlay."""
    if len(container) > slot_max:
        raise PersistentBootError("container exceeds target slot capacity")
    to_write = container if truncate_bytes is None else container[:truncate_bytes]
    with VirtualNorImage(base_path, NOR_CAPACITY, NOR_ERASE_SIZE, NOR_PAGE_SIZE,
                         overlay_path=overlay_path) as nor:
        # Erase the full target container span (so an interrupted update leaves erased tail)
        span = max(len(container), NOR_ERASE_SIZE)
        erase_end = ((slot_offset + span + NOR_ERASE_SIZE - 1)
                     // NOR_ERASE_SIZE) * NOR_ERASE_SIZE
        for addr in range(slot_offset, erase_end, NOR_ERASE_SIZE):
            nor.erase(addr, NOR_ERASE_SIZE)
        pos = 0
        while pos < len(to_write):
            addr = slot_offset + pos
            chunk = min(NOR_PAGE_SIZE - (addr % NOR_PAGE_SIZE), len(to_write) - pos)
            nor.program(addr, to_write[pos:pos + chunk])
            pos += chunk
        readback = nor.read(slot_offset, len(to_write))
        if readback != to_write:
            nor.discard()
            raise PersistentBootError("virtual NOR readback mismatch after program")
        return {
            "slot_offset": hex(slot_offset),
            "bytes_written": len(to_write),
            "interrupted": truncate_bytes is not None,
            "sha256_written": hashlib.sha256(to_write).hexdigest(),
            "overlay_blocks": nor.overlay_blocks,
            "physical_nor_touched": False,
        }


def run_virtual_cold_boot(base_path: Path, overlay_path: Path,
                          expected_image_sha256: str | None = None,
                          stage_budget: int = 300_000_000,
                          kernel_instructions: int = 2_000_000) -> dict:
    """Execute modeled BootROM reset -> GFH validation -> actual ARM stage -> Linux."""
    started = time.monotonic()
    slot_errors = {}
    selected = None
    with VirtualNorImage(base_path, NOR_CAPACITY, NOR_ERASE_SIZE, NOR_PAGE_SIZE,
                         overlay_path=overlay_path) as nor:
        for slot_name, offset, max_len in (
            ("primary", PRIMARY_SLOT_OFFSET, PRIMARY_SLOT_MAX),
            ("recovery", RECOVERY_SLOT_OFFSET, RECOVERY_SLOT_MAX),
        ):
            try:
                stage_bytes, pkg_bytes, meta = parse_and_validate_gfh(nor, offset, max_len)
                selected = (slot_name, stage_bytes, pkg_bytes, meta)
                break
            except PersistentBootError as exc:
                slot_errors[slot_name] = str(exc)

    if selected is None:
        return {
            "mode": "virtual-persistent-cold-boot",
            "selected_slot": None,
            "bootrom_usb_recovery_entered": True,
            "slot_errors": slot_errors,
            "start_kernel_checkpoint_reached": False,
            "elapsed_seconds_host": round(time.monotonic() - started, 3),
            "hardware_verified": False,
            "synthetic_assumptions": [
                "LGFH synthetic container header at 0x00A000 (primary) and 0x200000 (recovery)",
                "USB BootROM fallback modeled as terminal state when both slots fail validation",
            ],
        }

    slot_name, stage_bytes, pkg_bytes, meta = selected
    _magic, img_len, _end, _crc = struct.unpack_from("<4I", pkg_bytes)
    image_bytes = pkg_bytes[16:16 + img_len]
    actual_img_sha = hashlib.sha256(image_bytes).hexdigest()

    cpu = ArmCpu(instructions_per_tick=10000, allow_upll_word_access=True,
                 lcd_panel="lcd-002")
    # Modeled cold-start hardware init prerequisites (synthetic equivalent of BootROM/EMI setup)
    cpu.write(PACKAGE_BASE, pkg_bytes)
    cpu.write(STAGE_BASE, stage_bytes)
    cpu.set_reg(UC_ARM_REG_CPSR, 0xD3)  # SVC, IRQ/FIQ masked

    error = None
    try:
        cpu.run_untraced_to(STAGE_BASE, IMAGE_BASE, count=stage_budget)
    except CpuFault as exc:
        error = str(exc)
    entry_reached = cpu.reg(UC_ARM_REG_PC) == IMAGE_BASE
    copied_ok = cpu.read(IMAGE_BASE, len(image_bytes)) == image_bytes
    if entry_reached:
        try:
            cpu.run(IMAGE_BASE, count=kernel_instructions)
        except CpuFault as exc:
            error = (error + "; " if error else "") + str(exc)
    status = struct.unpack("<I", cpu.read(STATUS_BASE, 4))[0]
    trace = struct.unpack("<7I", cpu.read(TRACE_BASE, 28))
    start_kernel_reached = bool(trace[0] == 0x4C415654 and trace[2] >= 1)
    sha_ok = (expected_image_sha256 is None or actual_img_sha == expected_image_sha256)
    return {
        "mode": "virtual-persistent-cold-boot",
        "selected_slot": slot_name,
        "slot_meta": meta,
        "slot_errors": slot_errors,
        "bootrom_usb_recovery_entered": False,
        "image_sha256": actual_img_sha,
        "expected_image_sha256_match": sha_ok,
        "stage_status": f"0x{status:08x}",
        "raw_kernel_entry_reached": entry_reached,
        "kernel_copy_matches_Image": copied_ok,
        "start_kernel_checkpoint_reached": start_kernel_reached,
        "trace_checkpoint": trace[2],
        "error": error,
        "passed": bool(entry_reached and copied_ok and start_kernel_reached and sha_ok and error is None),
        "elapsed_seconds_host": round(time.monotonic() - started, 3),
        "hardware_verified": False,
        "physical_nor_touched": False,
        "synthetic_assumptions": [
            "LGFH synthetic container header at 0x00A000 (primary) and 0x200000 (recovery)",
            "Cold-start EMI_REMAP/CACHE_CON defaults from BootMemorySetup (not full stock PLL/EMI init)",
            "Real ARM stage.bin and Linux kernel Image execute after BootROM loads from virtual NOR",
        ],
    }
