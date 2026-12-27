#!/usr/bin/env python3
"""Physical CL-02 LXF1 transfer acceptance over 0525:a4a6 via usb_serial_terminal.

Tests on the currently running LavOS phone (no reflash required):
  1. Empty file (/tmp/empty.bin)
  2. Multi-chunk binary with embedded 0x00 bytes (/tmp/lxf1.bin, 300 B)
  3. Corrupt commit CRC rejection (/tmp/bad.bin) -> ERROR(COMMIT, 5)
  4. Shell restoration (exec exit=0, lavos# prompt) + meminfo snapshot

Note: usb_serial_terminal treats byte 0x03 (Ctrl-C) on stdin as exit, so the
test payload avoids 0x03 while still exercising 0x00 and non-repeating binary.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import pty
import select
import subprocess
import sys
import termios
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "mt6261"))
import lavos_xfer_protocol as xp  # noqa: E402

BRIDGE = ROOT / "build/out/usb_serial_terminal"


class BridgeSession:
    def __init__(self, use_sudo: bool = True):
        cmd = (["sudo"] if use_sudo else []) + [str(BRIDGE)]
        self.master, slave = pty.openpty()
        attrs = termios.tcgetattr(slave)
        attrs[0] = attrs[1] = attrs[3] = 0  # raw pty
        attrs[2] |= termios.CS8
        termios.tcsetattr(slave, termios.TCSANOW, attrs)
        self.proc = subprocess.Popen(
            cmd, stdin=slave, stdout=slave, stderr=subprocess.PIPE,
            close_fds=True,
        )
        os.close(slave)

    def send(self, data: bytes, chunk: int = 64) -> None:
        for off in range(0, len(data), chunk):
            os.write(self.master, data[off:off + chunk])
            time.sleep(0.01)

    def read_until(self, marker: bytes, timeout: float = 10.0) -> bytes:
        buf = bytearray()
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            r, _, _ = select.select([self.master], [], [], 0.1)
            if r:
                try:
                    chunk = os.read(self.master, 4096)
                except OSError:
                    break
                if chunk:
                    buf.extend(chunk)
                    if marker in buf:
                        return bytes(buf)
        raise TimeoutError(f"timed out waiting for {marker!r}; got {bytes(buf[-200:])!r}")

    def read_frame(self, timeout: float = 10.0) -> xp.Frame:
        dec = xp.FrameStreamDecoder()
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            r, _, _ = select.select([self.master], [], [], 0.1)
            if r:
                chunk = os.read(self.master, 4096)
                if chunk:
                    frames = dec.feed(chunk)
                    if frames:
                        return frames[0]
        raise TimeoutError("timed out waiting for LXF1 response frame")

    def cmd(self, line: str, timeout: float = 10.0) -> str:
        self.send((line + "\n").encode("ascii"))
        return self.read_until(b"lavos# ", timeout=timeout).decode("utf-8", errors="replace")

    def close(self) -> None:
        try:
            os.write(self.master, b"\x03")
        except OSError:
            pass
        try:
            self.proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            self.proc.terminate()
            self.proc.wait(timeout=2)
        os.close(self.master)


def _safe_binary(length: int) -> bytes:
    out = bytearray()
    for i in range(length):
        b = 0 if (i % 19 == 0) else ((i * 37 + 13) & 0xFF)
        if b == 0x03:
            b = 0x04
        out.append(b)
    return bytes(out)


def run_transfer(s: BridgeSession, name: str, payload: bytes, session: int,
                 chunk_size: int = 128, corrupt_commit_crc: bool = False) -> dict:
    import io
    s.send(f"exec /bin/lavxfer_tty --dir /tmp --name {name}\n".encode("ascii"))
    time.sleep(0.4)
    # Drain echoed command line if present
    while select.select([s.master], [], [], 0.05)[0]:
        os.read(s.master, 4096)

    frames = list(xp.iter_file_frames(
        io.BytesIO(payload), session=session, chunk_size=chunk_size))
    if corrupt_commit_crc:
        last = xp.decode(frames[-1])
        length, crc = xp.decode_file_metadata(last.payload)
        frames[-1] = xp.encode(xp.Frame(
            last.kind, last.session, last.sequence,
            xp.encode_file_metadata(length, crc ^ 0xFFFFFFFF)))

    t0 = time.monotonic()
    resps = []
    for raw in frames:
        assert b"\x03" not in raw, "frame unexpectedly contains 0x03"
        s.send(raw, chunk=64)
        resps.append(s.read_frame(timeout=10.0))
    elapsed = time.monotonic() - t0
    tail = s.read_until(b"lavos# ", timeout=10.0).decode("utf-8", errors="replace")
    return {
        "name": name,
        "bytes": len(payload),
        "frames": len(frames),
        "elapsed_s": round(elapsed, 3),
        "throughput_bps": round(len(payload) / max(elapsed, 1e-6), 1),
        "acks": sum(1 for f in resps if f.kind == xp.ACK),
        "errors": [list(xp.decode_error(f)) for f in resps if f.kind == xp.ERROR],
        "sha256": hashlib.sha256(payload).hexdigest(),
        "tail": tail.strip(),
    }


def main() -> int:
    if not BRIDGE.is_file():
        print(f"Missing {BRIDGE}; compile usb_serial_terminal first.", file=sys.stderr)
        return 1
    s = BridgeSession(use_sudo=(os.geteuid() != 0))
    try:
        # Synchronize to lavos# prompt.
        s.send(b"\n")
        s.read_until(b"lavos# ", timeout=10.0)
        mem_before = s.cmd("meminfo")

        r_empty = run_transfer(s, "empty.bin", b"", session=10)
        r_bin = run_transfer(s, "lxf1.bin", _safe_binary(300), session=11)
        r_bad = run_transfer(s, "bad.bin", b"crc-check", session=12, corrupt_commit_crc=True)
        mem_after = s.cmd("meminfo")
        ls_tmp = s.cmd("ls /tmp")
        uptime = s.cmd("uptime")
        interrupts = s.cmd("interrupts")

        passed = (
            r_empty["acks"] == 2 and "exec exit=0" in r_empty["tail"]
            and r_bin["acks"] == 5 and "exec exit=0" in r_bin["tail"]
            and r_bad["errors"] == [[xp.COMMIT, 5]]
            and "lxf1.bin" in ls_tmp
            and "empty.bin" in ls_tmp
            and "bad.bin" not in ls_tmp
        )
        result = {
            "schema": "lavos-cl02-physical-lxf1-v1",
            "passed": passed,
            "hardware_verified": passed,
            "transfers": [r_empty, r_bin, r_bad],
            "ls_tmp": ls_tmp.strip(),
            "uptime": uptime.strip(),
            "interrupts": interrupts.strip(),
            "mem_before": mem_before.strip(),
            "mem_after": mem_after.strip(),
        }
        print(json.dumps(result, indent=2))
        return 0 if passed else 1
    finally:
        s.close()


if __name__ == "__main__":
    raise SystemExit(main())
