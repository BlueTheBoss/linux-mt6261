#!/usr/bin/env python3
"""Decode the physical INPUT-001 scan in the documented press order."""
import argparse
import json
from pathlib import Path
import re
import struct


# Pinned legacy keypad.c and Linux 3.18.140 include/uapi/linux/input.h.
ORDER = (
    ("left soft", 59), ("right soft", 60), ("up", 103), ("down", 108),
    ("left", 105), ("right", 106), ("OK", 352), ("call", 231),
    ("0", 11), ("1", 2), ("2", 3), ("3", 4), ("4", 5), ("5", 6),
    ("6", 7), ("7", 8), ("8", 9), ("9", 10), ("*", 55), ("#", 523),
)
HEADER = b"Key event bytes (16-byte Linux input_event)"


def decode(data):
    scans = []
    for block in data.split(HEADER)[1:]:
        part, prompt, _ = block.partition(b"lavos> ")
        # The gadget TTY may add a second CR before LF.
        rows = part.split(b"\n")[1:]
        if rows and not rows[-1]:
            rows.pop()
        events = []
        for index, line in enumerate(rows, 1):
            if not re.fullmatch(rb"(?:[0-9a-fA-F]{2} ){15}[0-9a-fA-F]{2}", line.strip()):
                raise ValueError(f"malformed event {index} in scan {len(scans)+1}")
            sec, usec, kind, code, value = struct.unpack("<iiHHi", bytes.fromhex(line.decode()))
            if not 0 <= usec < 1000000:
                raise ValueError(f"invalid timeval in event {index}")
            events.append((sec * 1000000 + usec, kind, code, value))
        scans.append({"complete": bool(prompt), "events": events})
    if not scans:
        raise ValueError("no keys scan found")
    expected = [event for _, code in ORDER for state in (1, 0)
                for event in ((1, code, state), (0, 0, 0))]
    actual = [event[1:] for event in scans[0]["events"]]
    return {"expected_order": ORDER, "first_scan_exact": (
        scans[0]["complete"] and actual == expected), "scans": scans}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("transcript", type=Path)
    args = parser.parse_args()
    try:
        result = decode(args.transcript.read_bytes())
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["first_scan_exact"] else 1)
