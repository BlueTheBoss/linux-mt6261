#!/usr/bin/env python3
"""Safe, RAM-only host workflow for the LavOS standalone LED probe.

This intentionally exposes only USB status, bounded probe transfer/readback,
and an explicit jump. It does not wrap the legacy flash/backup/restore menu.
"""

from __future__ import annotations

import argparse
import hashlib
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MTK_DUMP = ROOT / "references/re-mt6261/mediatek_flash/mtk_dump"
MTK_HOLD = ROOT / "build/out/mt6261/host-tools/mtk_dump_hold/mtk_dump_hold"
PROBE = ROOT / "build/out/mt6261/standalone-probe/probe.bin"
LOAD_ADDR = 0x70008800
PROBE_SIZE = 20
PROBE_SHA256 = "73593dc242a473d592b794ce5a38d34d59583c0d65be59d160f7af14c4dbaace"


def check_probe() -> bytes:
    if not PROBE.is_file():
        raise RuntimeError(f"missing {PROBE}; use the existing verified probe artifact")
    data = PROBE.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if len(data) != PROBE_SIZE or digest != PROBE_SHA256:
        raise RuntimeError(
            f"probe artifact mismatch: {len(data)} bytes, SHA-256 {digest}"
        )
    return data


def run_mtk(*args: str) -> None:
    if not MTK_DUMP.is_file():
        raise RuntimeError(f"missing legacy BootROM tool: {MTK_DUMP}")
    subprocess.run([str(MTK_DUMP), *args], cwd=ROOT, check=True)


def read_probe() -> bytes:
    with tempfile.NamedTemporaryFile(prefix="lavos-probe-readback-") as output:
        run_mtk(
            "connect",
            "read32",
            hex(LOAD_ADDR),
            str(PROBE_SIZE),
            output.name,
        )
        output.seek(0)
        return output.read()


def verify_probe() -> None:
    expected = check_probe()
    actual = read_probe()
    if actual != expected:
        raise RuntimeError(
            "SYSRAM does not contain the verified probe; run `prepare` before `jump`"
        )
    print(f"verified {len(actual)} bytes at {LOAD_ADDR:#010x}")
    print(f"SHA-256 {hashlib.sha256(actual).hexdigest()}")


def usb_status() -> int:
    root = Path("/sys/bus/usb/devices")
    if not root.is_dir():
        print("USB sysfs unavailable; this does not indicate target execution state")
        return 1
    found = False
    for device in sorted(root.iterdir()):
        try:
            vid = (device / "idVendor").read_text().strip().lower()
            pid = (device / "idProduct").read_text().strip().lower()
        except OSError:
            continue
        if vid == "0e8d" and pid == "0003":
            print(f"{device.name}: MediaTek 0e8d:0003 (BROM or custom USB)")
            found = True
    if not found:
        print("0e8d:0003 not currently enumerated")
    print("USB enumeration does not prove CPU execution state")
    return 0


def prepare() -> None:
    expected = check_probe()
    print(
        f"transferring {len(expected)} volatile SYSRAM bytes to {LOAD_ADDR:#010x}; "
        "no flash operation"
    )
    with tempfile.NamedTemporaryFile(prefix="lavos-probe-verify-") as output:
        run_mtk(
            "connect",
            "send_da",
            str(PROBE),
            hex(LOAD_ADDR),
            "0",
            "read32",
            hex(LOAD_ADDR),
            str(PROBE_SIZE),
            output.name,
        )
        output.seek(0)
        actual = output.read()
    if actual != expected:
        raise RuntimeError("probe transfer readback mismatch; jump was not issued")
    print(f"verified {len(actual)} bytes; SHA-256 {PROBE_SHA256}")


def jump(hold_seconds: int | None) -> None:
    verify_probe()
    if hold_seconds is None:
        run_mtk("connect", "jump_da", hex(LOAD_ADDR))
        return
    if not MTK_HOLD.is_file():
        raise RuntimeError(
            f"missing {MTK_HOLD}; build it with tools/mt6261/build_mtk_dump_hold.sh"
        )
    subprocess.run(
        [
            str(MTK_HOLD),
            "--hold-after-jump",
            str(hold_seconds),
            "connect",
            "jump_da",
            hex(LOAD_ADDR),
        ],
        cwd=ROOT,
        check=True,
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="LavOS RAM probe controller: no flash/backup/restore commands"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("status", help="read USB enumeration only")
    commands.add_parser("prepare", help="transfer and verify the 20-byte RAM probe")
    commands.add_parser("verify", help="read back and verify the probe before jump")
    commands.add_parser("jump", help="verify probe, then jump; host exits")
    hold_parser = commands.add_parser(
        "hold", help="verify probe, jump, then hold libusb open without traffic"
    )
    hold_parser.add_argument("seconds", type=int, nargs="?", default=30)
    args = parser.parse_args()

    try:
        if args.command == "status":
            return usb_status()
        if args.command == "prepare":
            prepare()
        elif args.command == "verify":
            verify_probe()
        elif args.command == "jump":
            jump(None)
        elif args.command == "hold":
            if not 1 <= args.seconds <= 300:
                raise RuntimeError("hold duration must be between 1 and 300 seconds")
            jump(args.seconds)
    except (OSError, subprocess.CalledProcessError, RuntimeError) as exc:
        print(f"lavos_ram_probe: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
