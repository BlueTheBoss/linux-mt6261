#!/usr/bin/env python3
"""Build a deterministic RAM initramfs and SD ROMFS native acceptance fixture."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools" / "mt6261"))
import audit_bflt  # noqa: E402
import build_rootfs  # noqa: E402


APPLETS = (
    "cat", "cp", "date", "df", "echo", "env", "false", "head", "id",
    "ls", "md5sum", "mkdir", "mv", "pwd", "rm", "rmdir", "sleep",
    "stat", "sync", "tail", "test", "touch", "true", "uname", "wc",
    "clear", "find", "grep", "init", "dmesg", "hexdump", "mdev",
    "mount", "umount", "ps", "hush",
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _compile(out: Path, name: str, sources: list[Path]) -> Path:
    binary = out / (name + ".bflt")
    subprocess.run([
        str(ROOT / "tools/mt6261/toolchain/lavos-cc"),
        "-o", str(binary), *[str(source) for source in sources],
    ], cwd=ROOT, check=True)
    report = audit_bflt.audit_bflt(binary, min_stack_bytes=2048)
    if not report.get("passed"):
        raise RuntimeError("bFLT audit failed for " + name)
    return binary


def _build_recovery_faults(out: Path, binaries: dict) -> dict:
    """Create disposable SD images for actual guest rootfs recovery tests."""
    faults = out / "faults"
    faults.mkdir(parents=True, exist_ok=True)
    cases = {}

    for name, entries in (
        ("missing-init", {"bin/lavsh": binaries["bin/lavsh"]}),
        ("missing-shell", {"bin/lavinit": binaries["bin/lavinit"]}),
        ("bad-init-executable", {
            "bin/lavinit": None,
            "bin/lavsh": binaries["bin/lavsh"],
        }),
    ):
        image = faults / (name + ".img")
        manifest = faults / (name + ".manifest.json")
        if name == "bad-init-executable":
            bad = faults / "not-a-bflt.bin"
            bad.write_bytes(b"not-a-bFLT-executable\0")
            entries = dict(entries)
            entries["bin/lavinit"] = bad
        built = build_rootfs.build_rootfs(
            image, entries, version="lavos-root-recovery-" + name,
            total_sectors=2048, manifest_out=manifest,
        )
        cases[name] = {
            "image": image.name, "manifest": manifest.name,
            "sha256": built["disk_sha256"], "bytes": built["disk_bytes"],
        }

    base = out / "system-rootfs-sd.img"
    for name, offset in (
        ("invalid-partition-table", 0),
        ("invalid-romfs", 64 * 512),
    ):
        image = faults / (name + ".img")
        data = bytearray(base.read_bytes())
        data[offset:offset + 512] = bytes(512)
        image.write_bytes(data)
        cases[name] = {
            "image": image.name, "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "corruption_offset": offset, "corruption_bytes": 512,
            "source_image_sha256": sha256(base),
        }

    result = {
        "schema": "lavos-root-recovery-fault-fixtures-v1",
        "physical_writes": False,
        "cases": cases,
    }
    (faults / "manifest.json").write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return result


def build(out: Path, busybox: Path, busybox_config: Path) -> dict:
    out = out.resolve()
    busybox = busybox.resolve()
    if any(ch.isspace() for ch in str(out)):
        raise ValueError("build output path must not contain whitespace")
    out.mkdir(parents=True, exist_ok=True)
    if not busybox.is_file():
        raise FileNotFoundError("BusyBox bFLT is missing: " + str(busybox))
    if not busybox_config.is_file():
        raise FileNotFoundError("BusyBox configuration is missing: " + str(busybox_config))
    bb_report = audit_bflt.audit_bflt(busybox, min_stack_bytes=16384)
    if not bb_report.get("passed"):
        raise RuntimeError("BusyBox bFLT audit failed")
    configured = set()
    for line in busybox_config.read_text(encoding="utf-8").splitlines():
        if line.startswith("CONFIG_") and line.endswith("=y"):
            configured.add(line[7:-2].lower())
    missing = sorted(applet for applet in APPLETS if applet not in configured)
    if missing:
        raise ValueError("BusyBox config lacks configured applets: " + ", ".join(missing))

    source_names = {
        "lavinit": ["tools/mt6261/userspace/lavinit.c"],
        "lavsh": ["tools/mt6261/userspace/lavsh.c"],
        "libc_smoke": ["tools/mt6261/userspace/libc_smoke.c"],
        "lavvm_demo": ["tools/mt6261/userspace/lavvm_demo.c",
                       "userspace/lavvm/lavvm.c"],
        "lxf1_probe": ["tools/mt6261/userspace/lxf1_guest_probe.c",
                       "userspace/lavxfer/file_txn.c",
                       "userspace/lavxfer/posix_writer.c"],
        "lavxfer_tty": ["tools/mt6261/userspace/lavxfer_tty.c",
                        "userspace/lavxfer/lavxfer.c",
                        "userspace/lavxfer/file_txn.c",
                        "userspace/lavxfer/posix_writer.c",
                        "userspace/lavxfer/transfer.c"],
    }
    binaries = {"bin/busybox": busybox}
    sources = {}
    for name, source_names_for_binary in source_names.items():
        source_paths = [ROOT / source_name for source_name in source_names_for_binary]
        binary = _compile(out, name, source_paths)
        binaries["bin/" + name] = binary
        sources["bin/" + name] = {
            "sources": [source.relative_to(ROOT).as_posix() for source in source_paths],
            "source_sha256": {source.relative_to(ROOT).as_posix(): sha256(source)
                              for source in source_paths},
        }
    sources["bin/busybox"] = {
        "source": "tools/mt6261/toolchain/build_busybox_nommu.sh",
        "source_sha256": sha256(ROOT / "tools/mt6261/toolchain/build_busybox_nommu.sh"),
        "config": str(busybox_config.resolve().relative_to(ROOT)),
        "config_sha256": sha256(busybox_config),
    }
    symlinks = {"bin/" + applet: "busybox" for applet in APPLETS}
    symlinks["bin/sh"] = "busybox"

    manifest = out / "system-rootfs.manifest.json"
    image = out / "system-rootfs-sd.img"
    toolchain = subprocess.check_output(
        ["arm-none-eabi-gcc", "--version"], text=True).splitlines()[0]
    rootfs = build_rootfs.build_rootfs(
        image,
        binaries,
        version="lavos-stage0-3-native-acceptance-v1",
        total_sectors=2048,
        manifest_out=manifest,
        symlinks=symlinks,
        provenance=sources,
    )

    initramfs_lines = [
        "dir /bin 0755 0 0",
        "dir /dev 0755 0 0",
        "dir /etc 0755 0 0",
        "dir /mnt 0755 0 0",
        "dir /proc 0555 0 0",
        "dir /sys 0555 0 0",
        "dir /tmp 01777 0 0",
        "slink /init bin/lavinit 0777 0 0",
    ]
    for rel, path in sorted(binaries.items()):
        initramfs_lines.append("file /%s %s 0755 0 0" % (rel, path))
    for rel, target in sorted(symlinks.items()):
        initramfs_lines.append("slink /%s %s 0777 0 0" % (rel, target))
    manifest_list = out / "initramfs.list"
    manifest_list.write_text("\n".join(initramfs_lines) + "\n", encoding="utf-8")

    init_manifest = {
        "schema": "lavos-native-acceptance-initramfs-v1",
        "toolchain": toolchain,
        "busybox_sha256": sha256(busybox),
        "busybox_config_sha256": sha256(busybox_config),
        "applets": list(APPLETS),
        "files": {
            "/init": {"target": "bin/lavinit",
                      "target_sha256": hashlib.sha256(b"bin/lavinit").hexdigest(),
                      "mode": "0777", "format": "symlink"},
            **{
                "/" + rel: {
                    "sha256": sha256(path), "mode": "0755", "format": "bFLT v4",
                    **sources.get(rel, {}),
                }
                for rel, path in sorted(binaries.items())
            },
            **{
                "/" + rel: {"target": target, "mode": "0777", "format": "symlink"}
                for rel, target in sorted(symlinks.items())
            },
        },
        "initramfs_list": manifest_list.name,
        "initramfs_list_sha256": sha256(manifest_list),
        "system_rootfs_manifest": manifest.name,
        "system_rootfs_sha256": rootfs["disk_sha256"],
        "read_only_system": True,
        "writable_ram_tmpfs_limit_bytes": 262144,
        "physical_storage_writes": False,
    }
    output_manifest = out / "native-acceptance.manifest.json"
    output_manifest.write_text(json.dumps(init_manifest, indent=2, sort_keys=True) + "\n",
                               encoding="utf-8")
    recovery_faults = _build_recovery_faults(out, binaries)
    return {
        "output": str(out),
        "initramfs_list": str(manifest_list),
        "initramfs_list_sha256": sha256(manifest_list),
        "rootfs_image": str(image),
        "rootfs_sha256": rootfs["disk_sha256"],
        "rootfs_manifest": str(manifest),
        "acceptance_manifest": str(output_manifest),
        "busybox_sha256": sha256(busybox),
        "native_binaries": {
            rel: {"sha256": sha256(path), "bytes": path.stat().st_size}
            for rel, path in sorted(binaries.items())
        },
        "recovery_faults": recovery_faults,
        "applets": len(APPLETS),
        "physical_writes": False,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--busybox", type=Path,
                        default=ROOT / "build/out/busybox.bflt")
    parser.add_argument("--busybox-config", type=Path,
                        default=ROOT / "build/toolchain-nommu/busybox-1.36.1/.config")
    args = parser.parse_args(argv)
    try:
        result = build(args.out, args.busybox, args.busybox_config)
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        print(json.dumps({"passed": False, "error": str(exc)}, indent=2), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
