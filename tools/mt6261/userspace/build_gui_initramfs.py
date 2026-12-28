#!/usr/bin/env python3
"""Build a deterministic cpio file list for the integrated LavOS GUI image."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools" / "mt6261"))
import audit_bflt  # noqa: E402


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def build(output: Path, init: Path, lavshell: Path, lavsh: Path, busybox: Path,
          shell_provenance: str, timing: Path | None = None) -> dict:
    output = output.resolve()
    inputs = {
        "/init": init.resolve(),
        "/bin/lavshell": lavshell.resolve(),
        "/bin/lavsh": lavsh.resolve(),
        "/bin/busybox": busybox.resolve(),
    }
    if timing is not None:
        inputs["/bin/lavtime"] = timing.resolve()
    if any(ch.isspace() for ch in str(output)) or any(
        any(ch.isspace() for ch in str(path)) for path in inputs.values()
    ):
        raise ValueError("Kbuild cpio manifest paths must not contain whitespace")

    for guest_path, path in inputs.items():
        if not path.is_file():
            raise FileNotFoundError(f"missing {guest_path} input: {path}")
        report = audit_bflt.audit_bflt(path, min_stack_bytes=8192)
        if not report.get("passed"):
            raise ValueError(f"bFLT audit failed for {guest_path}: {report}")

    output.mkdir(parents=True, exist_ok=True)
    lines = [
        "dir /bin 0755 0 0",
        "dir /dev 0755 0 0",
        "dir /dev/pts 0755 0 0",
        "dir /proc 0555 0 0",
        "dir /sys 0555 0 0",
        "dir /tmp 01777 0 0",
        "dir /mnt 0755 0 0",
        "dir /apps 0755 0 0",
        "dir /data 0755 0 0",
        "dir /home 0755 0 0",
        "dir /media 0755 0 0",
        "dir /var 0755 0 0",
        "dir /var/log 0755 0 0",
    ]
    for guest_path, path in inputs.items():
        mode = "0755"
        lines.append(f"file {guest_path} {path} {mode} 0 0")
    lines.append("slink /bin/sh busybox 0777 0 0")

    manifest_list = output / "initramfs.list"
    manifest_list.write_text("\n".join(lines) + "\n", encoding="utf-8")
    manifest = {
        "schema": "lavos-gui-initramfs-v1",
        "physical_writes": False,
        "shell_provenance": shell_provenance,
        "entries": [
            {
                "guest_path": guest_path,
                "host_path": path.relative_to(ROOT).as_posix()
                if path.is_relative_to(ROOT) else str(path),
                "bytes": path.stat().st_size,
                "sha256": digest(path),
            }
            for guest_path, path in inputs.items()
        ],
        "initramfs_list": manifest_list.name,
        "initramfs_list_sha256": digest(manifest_list),
    }
    manifest_path = output / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--init", required=True, type=Path)
    parser.add_argument("--lavshell", required=True, type=Path)
    parser.add_argument("--lavsh", required=True, type=Path)
    parser.add_argument("--busybox", required=True, type=Path)
    parser.add_argument("--timing", type=Path)
    parser.add_argument("--shell-provenance", default="rebuilt-from-current-source")
    args = parser.parse_args()
    result = build(args.output, args.init, args.lavshell, args.lavsh, args.busybox,
                   args.shell_provenance, args.timing)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
