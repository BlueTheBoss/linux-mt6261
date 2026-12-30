#!/usr/bin/env python3
"""Build a tiny RAM coordinator for the real Linux application-XIP guest run."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]


def build(output: Path, busybox: bool = False,
          busybox_pipeline: bool = False) -> dict:
    if busybox and busybox_pipeline:
        raise ValueError("select either BusyBox true or the Hush pipeline")
    output = output.resolve()
    if any(char.isspace() for char in str(output)):
        raise ValueError("output path must not contain whitespace")
    output.mkdir(parents=True, exist_ok=True)
    init = output / "app_xip_probe.bflt"
    command = [
        str(ROOT / "tools/mt6261/toolchain/lavos-cc"),
    ]
    if busybox_pipeline:
        command.append("-DAPP_XIP_BUSYBOX_PIPELINE=1")
    elif busybox:
        command.append("-DAPP_XIP_BUSYBOX=1")
    command.extend(["-o", str(init),
        str(ROOT / "tools/mt6261/userspace/app_xip_probe.c"),
    ])
    subprocess.run(command, cwd=ROOT, check=True)
    digest = hashlib.sha256(init.read_bytes()).hexdigest()
    manifest_list = output / "initramfs.list"
    manifest_list.write_text("\n".join((
        "dir /dev 0755 0 0",
        "dir /xip 0755 0 0",
        "nod /dev/console 0600 0 0 c 5 1",
        "nod /dev/kmsg 0600 0 0 c 1 11",
        f"file /init {init} 0755 0 0",
    )) + "\n", encoding="utf-8")
    report = {
        "schema": "lavos-app-xip-probe-initramfs-v1",
        "physical_storage_writes": False,
        "native_coordinator": {
            "source": "tools/mt6261/userspace/app_xip_probe.c",
            "path": str(init),
            "format": "bFLT v4; RAM-loaded initramfs coordinator",
            "size_bytes": init.stat().st_size,
            "sha256": digest,
        },
        "initramfs_list": str(manifest_list),
        "initramfs_list_sha256": hashlib.sha256(
            manifest_list.read_bytes()).hexdigest(),
        "application_payload": "provided separately from the virtual NOR ROMFS",
        "runs_application_repetitions": 2,
        "busybox_applet_mode": busybox or busybox_pipeline,
        "busybox_pipeline_mode": busybox_pipeline,
    }
    (output / "manifest.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--busybox", action="store_true",
                        help="invoke the directly mapped payload as BusyBox true")
    parser.add_argument("--busybox-pipeline", action="store_true",
                        help="invoke a GOTPIC BusyBox Hush echo/grep pipeline")
    args = parser.parse_args()
    try:
        report = build(args.output, busybox=args.busybox,
                       busybox_pipeline=args.busybox_pipeline)
    except (OSError, subprocess.CalledProcessError, ValueError) as exc:
        print("build_app_xip_probe: " + str(exc), file=sys.stderr)
        return 1
    print("init=%s bytes=%d sha256=%s" % (
        report["native_coordinator"]["path"],
        report["native_coordinator"]["size_bytes"],
        report["native_coordinator"]["sha256"]))
    print("initramfs=%s" % report["initramfs_list"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
