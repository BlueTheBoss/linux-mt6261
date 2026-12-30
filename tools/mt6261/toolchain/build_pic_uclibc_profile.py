#!/usr/bin/env python3
"""Build an isolated PIC uClibc-ng sysroot for MT6261 application-XIP tests."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tarfile

ROOT = Path(__file__).resolve().parents[3]
WORK = ROOT / "build/toolchain-nommu/pic-profile"
ARCHIVE = ROOT / "build/toolchain-nommu/dl/uClibc-ng-1.0.50.tar.xz"
ARCHIVE_SHA256 = "aed867251f4823a74ea5e3a3993d3a7c123280abe15e38dc206770c3968f21cf"
CONFIG = ROOT / "configs/uclibc_mt6261_nommu_pic_defconfig"
SOURCE_NAME = "uClibc-ng-1.0.50"


def digest(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(block)
    return hasher.hexdigest()


def run_checked(command: list[str], cwd: Path, log: Path, env: dict[str, str]) -> None:
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("w", encoding="utf-8") as output:
        subprocess.run(command, cwd=cwd, env=env, stdout=output,
                       stderr=subprocess.STDOUT, check=True, text=True)


def extract_source(source: Path) -> None:
    if source.exists():
        return
    source.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(ARCHIVE, "r:xz") as archive:
        members = archive.getmembers()
        for member in members:
            target = (source.parent / member.name).resolve()
            if target != source.parent.resolve() and source.parent.resolve() not in target.parents:
                raise ValueError("uClibc archive contains an unsafe path")
        archive.extractall(source.parent, members=members, filter="data")


def build(jobs: int) -> dict:
    if digest(ARCHIVE) != ARCHIVE_SHA256:
        raise ValueError("pinned uClibc-ng archive hash mismatch")
    WORK.mkdir(parents=True, exist_ok=True)
    source = WORK / SOURCE_NAME
    extract_source(source)
    headers_dir = ROOT / "build/toolchain-nommu/sysroot/usr/include"
    config_text = CONFIG.read_text(encoding="utf-8")
    config_text = re.sub(
        r'^KERNEL_HEADERS=.*$',
        f'KERNEL_HEADERS="{headers_dir}"',
        config_text,
        flags=re.MULTILINE,
    )
    (source / ".config").write_text(config_text, encoding="utf-8")
    sysroot = WORK / "sysroot"
    sysroot.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env["ARCH"] = "arm"
    run_checked(["make", "olddefconfig"], source, WORK / "olddefconfig.log", env)
    effective = (source / ".config").read_text(encoding="utf-8")
    if ("\nDOPIC=y\n" not in "\n" + effective or
            "\nUCLIBC_FORMAT_FLAT=y\n" not in "\n" + effective):
        raise RuntimeError("effective uClibc config lost DOPIC or FLAT")
    if "\n# ARCH_USE_MMU is not set\n" not in "\n" + effective:
        raise RuntimeError("effective uClibc config unexpectedly enabled MMU")
    if ("\nUCLIBC_USE_TIME64=y\n" in "\n" + effective or
            "\n# UCLIBC_USE_TIME64 is not set\n" not in "\n" + effective):
        raise RuntimeError("effective uClibc config is incompatible with Linux 3.18 ARM time syscalls")
    if ("-msingle-pic-base -mpic-register=r10" not in effective or
            "-fno-unwind-tables -fno-asynchronous-unwind-tables" not in effective or
            "-mno-pic-data-is-text-relative" not in effective):
        raise RuntimeError("effective uClibc config lost the ARM r10 single-GOT-base ABI")
    run_checked(["make", f"-j{jobs}", f"PREFIX={sysroot}"], source,
                WORK / "build.log", env)
    run_checked(["make", "HOSTCC=gcc -std=gnu11", f"PREFIX={sysroot}", "install"],
                source, WORK / "install.log", env)
    header = (sysroot / "usr/include/bits/uClibc_config.h").read_text(encoding="utf-8")
    types = (sysroot / "usr/include/bits/typesizes.h").read_text(encoding="utf-8")
    if ("#define __UCLIBC_USE_TIME64__ 1" in header or
            not re.search(r"^#define __TIME_T_TYPE\s+__SLONGWORD_TYPE$", types, re.MULTILINE)):
        raise RuntimeError("installed PIC sysroot does not use 32-bit Linux 3.18 time ABI")
    libc = sysroot / "usr/lib/libc.a"
    if not libc.is_file():
        raise RuntimeError("PIC build did not install usr/lib/libc.a")
    result = {
        "schema": "lavos-mt6261-pic-uclibc-profile-v1",
        "profile": "isolated ARM EABI, ARMv5TE, soft-float, NOMMU, bFLT, PIC-only uClibc-ng 1.0.50, Linux 3.18 32-bit time ABI",
        "pic_register": "r10",
        "compiler_flags": "-fPIC -fno-unwind-tables -fno-asynchronous-unwind-tables -mno-pic-data-is-text-relative -msingle-pic-base -mpic-register=r10",
        "got_convention": "single PIC base in r10; Linux 3.18 ARM NOMMU start_thread initializes r10 to mm->start_data",
        "application_xip_acceptance": "the isolated PIC libc archive is build-profile evidence; actual Linux guest execution is recorded separately in docs/evidence/optimization/application-xip-nor-guest.json; physical acceptance remains pending",
        "source_archive": str(ARCHIVE.relative_to(ROOT)),
        "source_archive_sha256": ARCHIVE_SHA256,
        "configuration": str(CONFIG.relative_to(ROOT)),
        "configuration_sha256": digest(CONFIG),
        "effective_config": str((source / ".config").relative_to(ROOT)),
        "effective_config_sha256": digest(source / ".config"),
        "sysroot": str(sysroot.relative_to(ROOT)),
        "libc_archive": str(libc.relative_to(ROOT)),
        "libc_archive_bytes": libc.stat().st_size,
        "libc_archive_sha256": digest(libc),
        "isolated_from_conventional_sysroot": True,
        "hardware_verified": False,
    }
    (WORK / "profile.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n",
                                        encoding="utf-8")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, default=min(os.cpu_count() or 1, 4))
    args = parser.parse_args()
    if args.jobs <= 0:
        parser.error("--jobs must be positive")
    try:
        result = build(args.jobs)
    except (OSError, subprocess.CalledProcessError, RuntimeError, ValueError) as exc:
        print("PIC uClibc profile build failed: " + str(exc))
        return 1
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
