"""Verify SD-001C CID/CSD word order without printing the private CID."""

import argparse
import itertools
import re
from pathlib import Path


def valid_crc7(data):
    # Left-aligned CRC7 (x^7 + x^3 + 1), followed by the SD end bit.
    crc = 0
    for value in data[:-1]:
        crc ^= value
        for _ in range(8):
            crc = ((crc << 1) ^ (0x12 if crc & 128 else 0)) & 255
    return data[-1] == (crc | 1)


def registers(raw, cmd):
    label = f"SD-001C CMD{cmd} RESP0..3=".encode()
    matches = re.findall(re.escape(label) + rb"([0-9a-f]{8}(?: [0-9a-f]{8}){3})\r?\n", raw)
    if len(matches) != 1:
        raise ValueError(f"expected one complete CMD{cmd} response")
    return [bytes.fromhex(word.decode()) for word in matches[0].split()]


def check(raw):
    blocks = [registers(raw, cmd) for cmd in (2, 9)]
    matches = []
    for perm in itertools.permutations(range(4)):
        for step in (1, -1):
            cid, csd = (b"".join(reg[i][::step] for i in perm) for reg in blocks)
            if valid_crc7(cid) and valid_crc7(csd):
                matches.append((perm, step, csd))
    if len(matches) != 1 or matches[0][:2] != ((3, 2, 1, 0), 1):
        raise ValueError(f"{len(matches)} matches, cannot confirm RESP3..0 MSB first")
    value = int.from_bytes(matches[0][2], "big")
    if value >> 126 != 1:
        raise ValueError("expected a CSD v2 card for this capture")
    return (((value >> 48) & 0x3fffff) + 1) * 1024


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("transcript", type=Path)
    args = parser.parse_args()
    try:
        sectors = check(args.transcript.read_bytes())
    except ValueError as error:
        parser.error(str(error))
    print(f"Unique match RESP3..0 MSB first, CSD v2, {sectors} sectors of 512 bytes")
