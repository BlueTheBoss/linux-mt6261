#!/usr/bin/env python3
"""Audit saved usb_serial_terminal traces for exact txprobe responses."""

import argparse
import json
from pathlib import Path
import re
import sys

IN_LINE = re.compile(r"^USB IN #\d+: (\d+) byte\(s\):(.*)$")
HEX_BYTE = re.compile(r"^[0-9a-fA-F]{2}$")
COMMAND = b"txprobe"
PROMPT = b"lavos> "
EXPECTED = b"A" * 64 + b"B" * 48


def audit(path: Path) -> dict:
    packets = []
    stream = bytearray()
    for line_number, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        match = IN_LINE.match(line)
        if not match:
            continue
        declared = int(match.group(1))
        tokens = match.group(2).split()
        if any(not HEX_BYTE.fullmatch(token) for token in tokens):
            raise ValueError(f"line {line_number}: malformed USB IN hex bytes")
        payload = bytes(int(token, 16) for token in tokens)
        if len(payload) != declared:
            raise ValueError(f"line {line_number}: declared {declared} bytes, found {len(payload)}")
        start = len(stream)
        stream.extend(payload)
        packets.append((start, len(stream), declared))

    responses = []
    cursor = 0
    while True:
        prompt = stream.find(PROMPT, cursor)
        if prompt < 0:
            break
        line_start = prompt + len(PROMPT)
        line_end = stream.find(b"\r\n", line_start)
        if line_end < 0:
            break
        command = _normalize_echo(bytes(stream[line_start:line_end]))
        cursor = line_end + 2
        if command != COMMAND:
            continue
        start = cursor
        end = stream.find(PROMPT, start)
        if end < 0:
            responses.append({"complete": False, "exact": False,
                              "received_bytes": len(stream) - start,
                              "transfer_lengths": _overlap_lengths(packets, start, len(stream))})
            break
        body = bytes(stream[start:end])
        responses.append({"complete": True, "exact": body == EXPECTED,
                          "received_bytes": len(body),
                          "transfer_lengths": _overlap_lengths(packets, start, end),
                          "unexpected_hex": body.hex() if body != EXPECTED else None})
        cursor = end

    return {"trace": str(path), "in_transfers": len(packets),
            "responses_found": len(responses), "exact_responses": sum(r["exact"] for r in responses),
            "responses": responses}


def _overlap_lengths(packets, start, end):
    return [length for packet_start, packet_end, length in packets
            if packet_start < end and packet_end > start]


def _normalize_echo(line: bytes) -> bytes:
    output = bytearray()
    index = 0
    while index < len(line):
        if line[index:index + 3] == b"\x08 \x08":
            if output:
                output.pop()
            index += 3
        elif line[index] == 0x08:
            if output:
                output.pop()
            index += 1
        else:
            output.append(line[index])
            index += 1
    return bytes(output)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path, help="saved --trace stderr file")
    parser.add_argument("--expect-count", type=int,
                        help="return failure unless this many exact responses are present")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if args.expect_count is not None and args.expect_count < 0:
        parser.error("--expect-count must be nonnegative")
    try:
        result = audit(args.trace)
    except (OSError, ValueError) as exc:
        print(f"usb_trace_audit: {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        print(f"IN transfers: {result['in_transfers']}")
        print(f"txprobe responses: {result['responses_found']}; exact: {result['exact_responses']}")
        for index, response in enumerate(result["responses"], 1):
            print(f"response {index}: complete={response['complete']} exact={response['exact']} "
                  f"bytes={response['received_bytes']} transfers={response['transfer_lengths']}")
    if args.expect_count is not None:
        return 0 if (result["responses_found"] == args.expect_count and
                     result["exact_responses"] == args.expect_count) else 1
    return 0 if (result["responses_found"] > 0 and
                 result["responses_found"] == result["exact_responses"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
