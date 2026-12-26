"""Strict RGB565 frame validation and conversion for LavFlash captures."""

from __future__ import annotations

import json
from pathlib import Path
import struct
import zlib

HEADER = struct.Struct("<4sHHHHIII")
MAGIC = b"LAFR"
VERSION = 1
RGB565_BE = 1
WIDTH = 128
HEIGHT = 160
FRAME_BYTES = WIDTH * HEIGHT * 2


def decode_frame(data: bytes) -> tuple[dict[str, int | str], bytes]:
    if len(data) < HEADER.size:
        raise ValueError("frame header is truncated")
    magic, version, width, height, pixel_format, sequence, length, checksum = HEADER.unpack_from(data)
    if magic != MAGIC or version != VERSION:
        raise ValueError("unsupported LavFlash frame header")
    if (width, height, pixel_format) != (WIDTH, HEIGHT, RGB565_BE):
        raise ValueError("frame geometry or pixel format does not match MT6261 RGB565")
    payload = data[HEADER.size:]
    if length != FRAME_BYTES or len(payload) != length:
        raise ValueError("frame payload length is invalid")
    if zlib.crc32(payload) != checksum:
        raise ValueError("frame payload CRC32 mismatch")
    metadata = {"width": width, "height": height, "format": "RGB565 big-endian",
                "sequence": sequence, "payload_bytes": length,
                "crc32": f"{checksum:08x}"}
    return metadata, payload


def write_ppm(payload: bytes, destination: Path) -> dict[str, int | str]:
    if len(payload) != FRAME_BYTES:
        raise ValueError("RGB565 payload must be exactly 40 KiB")
    rgb = bytearray(WIDTH * HEIGHT * 3)
    target = 0
    for offset in range(0, len(payload), 2):
        pixel = (payload[offset] << 8) | payload[offset + 1]
        red = ((pixel >> 11) & 0x1f) * 255 // 31
        green = ((pixel >> 5) & 0x3f) * 255 // 63
        blue = (pixel & 0x1f) * 255 // 31
        rgb[target:target + 3] = bytes((red, green, blue))
        target += 3
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(b"P6\n128 160\n255\n" + rgb)
    info = {"width": WIDTH, "height": HEIGHT, "format": "P6 RGB888",
            "rgb565_bytes": len(payload), "ppm_bytes": destination.stat().st_size}
    destination.with_suffix(destination.suffix + ".json").write_text(
        json.dumps(info, indent=2) + "\n")
    return info


def convert_capture(source: Path, destination: Path) -> dict[str, int | str]:
    metadata, payload = decode_frame(source.read_bytes())
    result = write_ppm(payload, destination)
    result.update({"sequence": metadata["sequence"], "crc32": metadata["crc32"]})
    return result
