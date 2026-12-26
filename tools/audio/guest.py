#!/usr/bin/env python3
"""Bounded, synthetic Linux PCM exchange. No physical DSP or audio MMIO."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import wave

from unicorn import UC_HOOK_MEM_WRITE

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "emulator"))
from lavemu.audio import SyntheticPcm, PERIOD_BYTES
from lavemu.kernel_probe import direct_image_probe, RAM_END

OPS = [1, 2, 2, 2, 3, 4] * 2 + [5]


def port_address(elf):
    symbols = subprocess.check_output(
        ["arm-none-eabi-nm", "-S", str(elf)], text=True)
    for line in symbols.splitlines():
        fields = line.split()
        if len(fields) == 4 and fields[3] == "lavemu_pcm_port":
            addr, size = (int(v, 16) for v in fields[:2])
            if (fields[2] in ("b", "B") and size == 12 + PERIOD_BYTES
                    and 0x8000 <= addr <= RAM_END - size and addr % 4 == 0):
                return addr
    raise ValueError("missing or invalid diagnostic port in kernel BSS")


class AudioProbe:
    def __init__(self, addr, inject=False):
        self.addr = addr
        self.faults = {1, 5} if inject else set()
        self.ops = ([1, 2, 2, 2, 2, 3, 3, 4] + OPS[6:]) if inject else OPS
        self.pcm = SyntheticPcm()
        self.events = []
        self.error = None

    def attach(self, cpu):
        cpu.uc.hook_add(UC_HOOK_MEM_WRITE, self.on_request, cpu,
                        begin=self.addr, end=self.addr)

    def on_request(self, uc, access, addr, size, op, cpu):
        if op == 0 and not self.events:  # kernel clearing BSS
            return
        if size != 4 or len(self.events) >= len(self.ops) or op != self.ops[len(self.events)]:
            self.error = f"unexpected request {op} width {size}"
            uc.emu_stop()
            return
        free, = struct.unpack("<I", cpu.read(addr + 8, 4))
        self.events.append([op, cpu.instruction_count, free])
        if len(self.events) - 1 in self.faults:
            # Synthetic xrun before transfer. A retry must carry the same period.
            cpu.write(addr + 4, struct.pack("<I", 0x100 + op))
            return
        payload = bytes(cpu.read(addr + 12, PERIOD_BYTES)) if op == 2 else b""
        reply = self.pcm.exchange(op, payload)
        if reply:
            cpu.write(addr + 12, reply)
        cpu.write(addr + 4, struct.pack("<I", op))
        if self.pcm.done:
            uc.emu_stop()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "build/audio/guest")
    parser.add_argument("--instructions", type=int, default=40000000)
    parser.add_argument("--profile", choices=("strict", "accelerated"), default="accelerated")
    parser.add_argument("--inject-xruns", action="store_true")
    parser.add_argument("--wav", type=Path)
    args = parser.parse_args()
    if not 0 < args.instructions <= 100000000:
        parser.error("instruction budget outside 1..100000000")
    image = args.out / "arch/arm/boot/Image"
    probe = AudioProbe(port_address(args.out / "vmlinux"), args.inject_xruns)
    result = direct_image_probe(image, instruction_count=args.instructions,
                                execution_profile=args.profile, usb_host_rtc=True,
                                audio_probe=probe)
    pcm = probe.pcm
    expected = struct.pack("<240h", *range(-30000, -30000 + 240 * 257, 257)) * 2
    captured = struct.pack("<80h", *range(-4000, 4080, 101)) * 2
    passed = (not result["error"] and not probe.error and pcm.done
              and [ev[0] for ev in probe.events] == probe.ops
              and pcm.playback == expected and pcm.capture == captured
              and not pcm.underruns and not pcm.overruns)
    if passed and args.wav:
        pcm.export_wav(str(args.wav))
        with wave.open(str(args.wav), "rb") as wav:
            passed = ((wav.getnchannels(), wav.getframerate(), wav.getsampwidth(),
                       wav.getnframes()) == (1, 8000, 2, 480)
                      and wav.readframes(480) == expected)
    report = {key: result[key] for key in (
        "instruction_count", "pc_after_run", "initcall_trace", "error")}
    report.update(synthetic=True, profile=args.profile, inject_xruns=args.inject_xruns,
                  passed=passed, protocol_error=probe.error,
                  image_sha256=hashlib.sha256(image.read_bytes()).hexdigest(),
                  playback_sha256=hashlib.sha256(pcm.playback).hexdigest(),
                  playback_bytes=len(pcm.playback), capture_bytes=len(pcm.capture),
                  events_op_instruction_free_pages=probe.events)
    print(json.dumps(report, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
