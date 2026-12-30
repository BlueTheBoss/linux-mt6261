#!/usr/bin/env python3
"""Build the bounded native userspace fixture for the HW-A Linux image."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[2]
CC = ROOT / "tools/mt6261/toolchain/lavos-cc"
BUSYBOX_APPLETS = ("cat", "echo", "env", "false", "grep", "true")


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def compile_bflt(out: Path, name: str, sources: list[str]) -> Path:
    path = out / (name + ".bflt")
    subprocess.run([str(CC), "-o", str(path), *[str(ROOT / s) for s in sources]],
                   cwd=ROOT, check=True)
    subprocess.run(["python3", str(ROOT / "tools/mt6261/audit_bflt.py"),
                    str(path), "--min-stack-bytes", "2048"], cwd=ROOT,
                    check=True, stdout=subprocess.DEVNULL)
    return path


def busybox_symlink_entries() -> list[str]:
    """Provide the applet paths used by exec_repro and supported pipelines."""
    return [f"slink /bin/{applet} busybox 0777 0 0" for applet in BUSYBOX_APPLETS]


def build(output: Path) -> dict:
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    userspace = ROOT / "build/out/userspace"
    userspace.mkdir(parents=True, exist_ok=True)
    specs = {
        "lavinit": ["tools/mt6261/userspace/lavinit.c"],
        "lavsh": ["tools/mt6261/userspace/lavsh.c"],
        "lavtest": ["tools/mt6261/userspace/lavtest.c"],
        "fb_rect_test": ["tools/mt6261/userspace/fb_rect_test.c"],
        "lavfb_bench": ["tools/mt6261/userspace/lavfb_bench.c"],
        "lavvm_demo": ["tools/mt6261/userspace/lavvm_demo.c",
                       "userspace/lavvm/lavvm.c"],
        "libc_smoke": ["tools/mt6261/userspace/libc_smoke.c"],
        "libc_fmt64_probe": ["tools/mt6261/userspace/libc_fmt64_probe.c"],
        "exec_repro": ["tools/mt6261/userspace/exec_repro.c"],
        "lavxfer_tty": ["tools/mt6261/userspace/lavxfer_tty.c",
                        "userspace/lavxfer/lavxfer.c",
                        "userspace/lavxfer/file_txn.c",
                        "userspace/lavxfer/posix_writer.c",
                        "userspace/lavxfer/transfer.c"],
    }
    binaries: dict[str, Path] = {}
    source_records: dict[str, list[dict]] = {}
    for name, sources in specs.items():
        binary = compile_bflt(userspace, name, sources)
        binaries[name] = binary
        source_records[name] = [
            {"path": source, "sha256": digest(ROOT / source)} for source in sources
        ]

    busybox = ROOT / "build/out/busybox.bflt"
    if busybox.is_file():
        busybox_elf = ROOT / "build/toolchain-nommu/busybox-1.36.1/busybox_unstripped"
        if not busybox_elf.is_file():
            raise RuntimeError(
                "BusyBox bFLT is present but its exact ELF is missing; rebuild it with "
                "tools/mt6261/toolchain/build_busybox_nommu.sh before HWA packaging")
        subprocess.run(["python3", str(ROOT / "tools/mt6261/audit_bflt.py"),
                        str(busybox), "--min-stack-bytes", "16384"], cwd=ROOT,
                       check=True, stdout=subprocess.DEVNULL)
        subprocess.run(["python3", str(ROOT / "tools/mt6261/audit_armv5te_bflt.py"),
                        str(busybox_elf), "--bflt", str(busybox)], cwd=ROOT,
                       check=True, stdout=subprocess.DEVNULL)
        binaries["busybox"] = busybox
        source_records["busybox"] = [{
            "path": "build/out/busybox.bflt",
            "sha256": digest(busybox),
            "provenance": "existing audited bFLT artifact; source/config provenance in docs/userspace/NOMMU_TOOLCHAIN_READINESS.md",
        }]

    acceptance_marker = output / "lavos-hardware-acceptance.marker"
    acceptance_marker.write_text(
        "LavOS Hardware Acceptance RAM-root policy v1\n", encoding="ascii")

    lines = [
        "dir /bin 0755 0 0", "dir /dev 0755 0 0", "dir /dev/pts 0755 0 0",
        "dir /etc 0755 0 0", "dir /mnt 0755 0 0", "dir /proc 0555 0 0",
        "dir /sys 0555 0 0", "dir /tmp 01777 0 0",
        "nod /dev/console 0600 0 0 c 5 1", "nod /dev/kmsg 0600 0 0 c 1 11",
        "nod /dev/fb0 0660 0 0 c 29 0", "nod /dev/ttyGS0 0660 0 0 c 253 0",
        f"file /init {binaries['lavinit']} 0755 0 0",
        f"file /etc/lavos-hardware-acceptance {acceptance_marker} 0444 0 0",
    ]
    for name, path in sorted(binaries.items()):
        lines.append(f"file /bin/{name} {path} 0755 0 0")
    lines.extend(busybox_symlink_entries())
    initramfs_list = output / "initramfs.list"
    initramfs_list.write_text("\n".join(lines) + "\n", encoding="utf-8")
    payload_bytes = sum(path.stat().st_size for path in binaries.values())
    manifest = {
        "schema": "lavos-hardware-acceptance-initramfs-v1",
        "init": "/init",
        "initramfs_list": str(initramfs_list.relative_to(ROOT)),
        "initramfs_list_sha256": digest(initramfs_list),
        "binaries": {
            "/bin/" + name: {
                "path": str(path.relative_to(ROOT)), "bytes": path.stat().st_size,
                "sha256": digest(path), "source": source_records[name],
            } for name, path in sorted(binaries.items())
        },
        "symlinks": {
            "/bin/" + applet: {"target": "busybox", "applet": applet}
            for applet in BUSYBOX_APPLETS
        },
        "sum_of_bflt_payload_bytes": payload_bytes,
        "runtime_policy": {
            "ram_root_when_sd_present": True,
            "sequential_processes": True,
            "temporary_backing_limit_bytes": 262144,
            "physical_storage_writes": False,
            "busybox_included_if_audited": "busybox" in binaries,
        },
    }
    manifest_path = output / "diagnostic-manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n",
                             encoding="utf-8")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = build(args.output)
    print(json.dumps({"binaries": len(result["binaries"]),
                      "payload_bytes": result["sum_of_bflt_payload_bytes"],
                      "manifest": result["initramfs_list"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
