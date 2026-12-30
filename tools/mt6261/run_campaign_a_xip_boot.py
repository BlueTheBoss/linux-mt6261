#!/usr/bin/env python3
"""Build a disposable virtual NOR image for Campaign A Profile D and cold-boot in LavEmu."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "emulator"))
sys.path.insert(0, str(ROOT / "tools/mt6261"))

import build_app_xip_nor_fixture  # noqa: E402
from lavemu.bus import VirtualLcdPanel  # noqa: E402
from lavemu.cpu import ArmCpu  # noqa: E402
from lavemu.memory import AddressSpace  # noqa: E402
from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_PC  # noqa: E402

NOR_BASE = 0x10000000
NOR_SIZE = 0x00400000
STUB_OFFSET = 0x00A5B0
XIP_OFFSET = 0x00A7B0
APP_OFFSET = 0x191000
APP_END = 0x1FC000
LOG_SIZE_DEFAULT = 16 * 1024


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def build_stub(out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    elf = out_dir / "xip_boot_stub.elf"
    bin_path = out_dir / "xip_boot_stub.bin"
    subprocess.run([
        "arm-none-eabi-gcc", "-march=armv5te", "-marm", "-nostdlib",
        "-T", str(ROOT / "tools/mt6261/xip_boot_stub.lds"),
        "-o", str(elf), str(ROOT / "tools/mt6261/xip_boot_stub.S"),
    ], check=True)
    subprocess.run(["arm-none-eabi-objcopy", "-O", "binary", str(elf), str(bin_path)], check=True)
    data = bin_path.read_bytes()
    if len(data) > (XIP_OFFSET - STUB_OFFSET):
        raise ValueError(f"xip_boot_stub.bin ({len(data)} B) exceeds 0x200-byte stub window")
    return bin_path


def find_symbol(vmlinux: Path, symbol: str) -> int:
    output = subprocess.check_output(["arm-none-eabi-nm", str(vmlinux)], text=True)
    for line in output.splitlines():
        fields = line.split()
        if len(fields) == 3 and fields[2] == symbol:
            return int(fields[0], 16)
    raise KeyError("symbol not found: " + symbol)


def decode_log(vmlinux: Path, cpu: ArmCpu) -> list[str]:
    raw = cpu.read(find_symbol(vmlinux, "__log_buf"),
                   struct.unpack("<I", cpu.read(find_symbol(vmlinux, "log_buf_len"), 4))[0] or LOG_SIZE_DEFAULT)
    first = struct.unpack("<I", cpu.read(find_symbol(vmlinux, "log_first_idx"), 4))[0]
    next_idx = struct.unpack("<I", cpu.read(find_symbol(vmlinux, "log_next_idx"), 4))[0]
    texts = []
    pos = first
    seen = 0
    while pos != next_idx and seen < len(raw) * 2:
        seen += 1
        if pos + 16 > len(raw):
            pos = 0
            continue
        _ts, record_len, text_len, dict_len, _fac, _flags = struct.unpack_from("<QHHHBB", raw, pos)
        if record_len == 0:
            pos = 0
            continue
        if record_len < 16 + text_len + dict_len or pos + record_len > len(raw):
            break
        texts.append(raw[pos + 16:pos + 16 + text_len].decode("utf-8", errors="replace"))
        pos = (pos + record_len) % len(raw)
    return texts


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile_dir", type=Path)
    parser.add_argument("--app-bflt", type=Path, default=ROOT / "build/out/lavshell-pic-xip.bflt")
    parser.add_argument("--instructions", type=int, default=80_000_000)
    parser.add_argument("--enable-cache-mpu", action="store_true")
    parser.add_argument("--out-dir", type=Path, default=ROOT / "build/out/campaign-a/coldboot-D")
    args = parser.parse_args()

    out_dir = args.out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    xip_image = (args.profile_dir / "arch/arm/boot/xipImage").read_bytes()
    vmlinux = args.profile_dir / "vmlinux"
    if len(xip_image) > (APP_OFFSET - XIP_OFFSET):
        raise ValueError(f"xipImage ({len(xip_image)} B) exceeds 0x1000A7B0..0x10191000 window ({APP_OFFSET - XIP_OFFSET} B)")

    stub_path = build_stub(out_dir)
    stub = stub_path.read_bytes()

    nor_path = out_dir / "virtual-nor.img"
    romfs_path = out_dir / "app.romfs"
    app_manifest = out_dir / "app-manifest.json"
    app_info = build_app_xip_nor_fixture.build(args.app_bflt, nor_path, romfs_path, app_manifest)

    nor = bytearray(nor_path.read_bytes())
    nor[STUB_OFFSET:STUB_OFFSET + len(stub)] = stub
    nor[XIP_OFFSET:XIP_OFFSET + len(xip_image)] = xip_image
    nor_path.write_bytes(nor)

    erase_xip_end = XIP_OFFSET + ((len(xip_image) + 4095) & ~4095)
    romfs_end = APP_OFFSET + app_info["romfs"]["size_bytes"]
    container = {
        "stub_offset": f"0x{STUB_OFFSET:06x}",
        "stub_bytes": len(stub),
        "xip_offset": f"0x{XIP_OFFSET:06x}",
        "xip_bytes": len(xip_image),
        "xip_end": f"0x{XIP_OFFSET + len(xip_image):06x}",
        "xip_erase_rounded_end": f"0x{erase_xip_end:06x}",
        "xip_headroom_bytes": APP_OFFSET - erase_xip_end,
        "app_romfs_offset": f"0x{APP_OFFSET:06x}",
        "app_romfs_bytes": app_info["romfs"]["size_bytes"],
        "app_romfs_end": f"0x{romfs_end:06x}",
        "app_headroom_bytes": APP_END - romfs_end,
        "protected_overlap": (erase_xip_end > APP_OFFSET) or (romfs_end > APP_END),
        "nor_sha256": sha256(bytes(nor)),
    }
    print("CONTAINER:", json.dumps(container, indent=2), flush=True)

    memory = AddressSpace.mt6261(nor_image=nor_path)
    cache_model = None
    if args.enable_cache_mpu:
        from lavemu.cache import AhbCacheMpuModel
        cache_model = AhbCacheMpuModel()
    cpu = ArmCpu(memory=memory, instructions_per_tick=10000,
                 execution_profile="accelerated", lcd_panel="st7735s",
                 rtc_profile="synthetic-progressing",
                 allow_upll_word_access=True,
                 cache_model=cache_model)
    lcd = next((d for d in cpu.mmio.devices if isinstance(d, VirtualLcdPanel)), None)
    tags = (5, 0x54410001, 1, 4096, 0,
            4, 0x54410002, 0x003FB000, 0,
            0, 0)
    cpu.write(0x00002000, struct.pack("<11I", *tags))
    cpu.uc.reg_write(UC_ARM_REG_CPSR, 0xD3)
    from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2
    cpu.uc.reg_write(UC_ARM_REG_R0, 0)
    cpu.uc.reg_write(UC_ARM_REG_R1, 0x4c415631)
    cpu.uc.reg_write(UC_ARM_REG_R2, 0x00002000)

    error = None
    try:
        cpu.run(entry=NOR_BASE + XIP_OFFSET, until=0, count=args.instructions)
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"

    try:
        log_lines = decode_log(vmlinux, cpu)
    except Exception as exc:
        log_lines = [f"<log decode error: {exc}>"]

    ppm_path = out_dir / "home.ppm"
    if lcd is not None and lcd.display_on:
        ppm_path.write_bytes(lcd.ppm_bytes())

    result = {
        "schema": "lavos-campaign-a-coldboot-v1",
        "container": container,
        "instruction_budget": args.instructions,
        "instruction_count": getattr(cpu, "instruction_count", None),
        "error": error,
        "lcd_display_on": lcd.display_on if lcd is not None else False,
        "lcd_ramwr_start_count": lcd.ramwr_start_count if lcd is not None else 0,
        "lcd_pixel_bytes_written": lcd.pixel_bytes_written if lcd is not None else 0,
        "lcd_pixel_overflow": lcd.pixel_overflow if lcd is not None else 0,
        "log_highlights": [l for l in log_lines if any(k in l for k in ("CAMPA-", "APP-XIP", "romfs", "physmap", "Linux version", "panic", "Oops", "AHB NOR"))],
        "hardware_verified": False,
    }
    (out_dir / "result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print("RESULT:", json.dumps(result, indent=2), flush=True)
    return 0 if error is None else 1


if __name__ == "__main__":
    raise SystemExit(main())
