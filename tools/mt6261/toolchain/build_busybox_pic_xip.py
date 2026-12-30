#!/usr/bin/env python3
"""Build and audit an isolated PIC/GOTPIC BusyBox XIP feasibility candidate.

This script copies the already configured conventional BusyBox source into a
separate build directory, recompiles it with the isolated r10 PIC uClibc
profile, converts the result to bFLT GOTPIC, and checks whether it fits the
reviewed disposable NOR fixture window. It never modifies the conventional
toolchain or accesses physical NOR.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / "build/toolchain-nommu/busybox-1.36.1"
WORK = ROOT / "build/toolchain-nommu/pic-profile/busybox-1.36.1"
PROFILE = ROOT / "build/toolchain-nommu/pic-profile/profile.json"
SYSROOT_BASE = ROOT / "build/toolchain-nommu/sysroot"
SYSROOT_PIC = ROOT / "build/toolchain-nommu/pic-profile/sysroot"
OUTPUT = ROOT / "build/out/app-xip-pic-libc"


def digest(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(block)
    return hasher.hexdigest()


def run_logged(command: list[str], cwd: Path, log: Path, *, input_text: str | None = None,
               allow_failure: bool = False) -> subprocess.CompletedProcess:
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("w", encoding="utf-8") as output:
        result = subprocess.run(command, cwd=cwd, input=input_text, text=True,
                                stdout=output, stderr=subprocess.STDOUT, check=False)
    if result.returncode and not allow_failure:
        raise subprocess.CalledProcessError(result.returncode, command)
    return result


def command_text(path: Path, lines: int = 60) -> str:
    if not path.exists():
        return ""
    return "\n".join(path.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:])


def build(jobs: int, prefer_applets: bool = False,
          standalone_shell: bool = False) -> dict:
    if not SOURCE.is_dir() or not (SOURCE / ".config").is_file():
        raise FileNotFoundError("configured conventional BusyBox source is missing")
    profile = json.loads(PROFILE.read_text(encoding="utf-8"))
    libc = ROOT / profile["libc_archive"]
    if digest(libc) != profile["libc_archive_sha256"]:
        raise ValueError("isolated PIC libc does not match profile manifest")
    if WORK.exists():
        shutil.rmtree(WORK)
    shutil.copytree(SOURCE, WORK, symlinks=True)
    if prefer_applets or standalone_shell:
        config = WORK / ".config"
        contents = config.read_text(encoding="utf-8")
        replacements = []
        if prefer_applets:
            replacements.append(("FEATURE_PREFER_APPLETS", None))
        if standalone_shell:
            replacements.extend((
                ("FEATURE_SH_STANDALONE", None),
                ("BUSYBOX_EXEC_PATH", '"/xip/bin/xip_tiny_pic_xip.bflt"'),
            ))
        for symbol, value in replacements:
            if value is None:
                disabled = f"# CONFIG_{symbol} is not set"
                enabled = f"CONFIG_{symbol}=y"
            else:
                enabled = f"CONFIG_{symbol}={value}"
                pattern = rf"^(?:# )?CONFIG_{re.escape(symbol)}(?:=.*| is not set)$"
                if re.search(pattern, contents, flags=re.MULTILINE):
                    contents = re.sub(pattern, enabled, contents, count=1,
                                      flags=re.MULTILINE)
                    continue
                contents += "\n" + enabled + "\n"
                continue
            if enabled not in contents:
                if disabled in contents:
                    contents = contents.replace(disabled, enabled, 1)
                else:
                    contents += "\n" + enabled + "\n"
        config.write_text(contents, encoding="utf-8")
    config_sha = digest(WORK / ".config")
    shutil.copyfile(WORK / ".config", OUTPUT / "busybox-pic.config")
    run_logged(["make", "clean"], WORK, OUTPUT / "busybox-pic-clean.log")
    shutil.copyfile(OUTPUT / "busybox-pic.config", WORK / ".config")

    compiler = "arm-none-eabi-gcc"
    include = subprocess.check_output(
        [compiler, "-print-file-name=include"], text=True).strip()
    libgcc = subprocess.check_output(
        [compiler, "-march=armv5te", "-marm", "-msoft-float",
         "-print-libgcc-file-name"], text=True).strip()
    crt = OUTPUT / "lavos_crt0_pic.o"
    ehabi_stub = OUTPUT / "lavos_ehabi_stubs.o"
    subprocess.run(["arm-none-eabi-as", "-march=armv5te", "-o", str(crt),
                    str(ROOT / "tools/mt6261/userspace/lavos_crt0_pic.S")],
                   cwd=ROOT, check=True)
    subprocess.run(["arm-none-eabi-as", "-march=armv5te", "-o", str(ehabi_stub),
                    str(ROOT / "tools/mt6261/userspace/lavos_ehabi_stubs.S")],
                   cwd=ROOT, check=True)
    extra_cflags = (
        f"-march=armv5te -marm -msoft-float -Os -nostdinc "
        f"-isystem {include} -isystem {SYSROOT_PIC / 'usr/include'} "
        f"-isystem {SYSROOT_BASE / 'usr/include'} "
        "-fno-stack-protector -fno-unwind-tables "
        "-fno-asynchronous-unwind-tables -fPIC "
        "-mno-pic-data-is-text-relative -msingle-pic-base "
        "-mpic-register=r10 -mno-thumb-interwork"
    )
    make_command = [
        "make", f"-j{jobs}", "HOSTCC=gcc -std=gnu11",
        "CROSS_COMPILE=arm-none-eabi-", "ARCH=arm", "SKIP_STRIP=y",
        f"EXTRA_CFLAGS={extra_cflags}",
        f"EXTRA_LDFLAGS=-nostdlib -Wl,-q,--gc-sections,-T,{ROOT / 'tools/mt6261/bflt_pic.ld'}",
        "LDLIBS=", "busybox_unstripped",
    ]
    make_result = run_logged(make_command, WORK,
                             OUTPUT / "busybox-pic-compile.log",
                             allow_failure=True)

    archives = [
        "applets/built-in.o", "archival/lib.a", "archival/libarchive/lib.a",
        "console-tools/lib.a", "coreutils/lib.a", "coreutils/libcoreutils/lib.a",
        "debianutils/lib.a", "klibc-utils/lib.a", "e2fsprogs/lib.a",
        "editors/lib.a", "findutils/lib.a", "init/lib.a", "libbb/lib.a",
        "libpwdgrp/lib.a", "loginutils/lib.a", "mailutils/lib.a",
        "miscutils/lib.a", "modutils/lib.a", "networking/lib.a",
        "networking/libiproute/lib.a", "networking/udhcp/lib.a",
        "printutils/lib.a", "procps/lib.a", "runit/lib.a", "selinux/lib.a",
        "shell/lib.a", "sysklogd/lib.a", "util-linux/lib.a",
        "util-linux/volume_id/lib.a",
    ]
    missing = [name for name in archives if not (WORK / name).is_file()]
    if missing:
        raise RuntimeError("BusyBox did not build required archives: " + ", ".join(missing))
    elf = OUTPUT / "busybox-pic-xip.elf"
    bflt = OUTPUT / "busybox-pic-xip.bflt"
    link = ["arm-none-eabi-ld", "-q", "--sort-common",
            "--sort-section=alignment", "--gc-sections",
            "--defsym=__xip_base=0x10191140",
            "-T", str(ROOT / "tools/mt6261/bflt_pic.ld"),
            "-o", str(elf), str(crt), str(ehabi_stub), "--start-group"]
    link.extend(str(WORK / name) for name in archives)
    link.extend([str(libc), libgcc, "--end-group"])
    run_logged(link, ROOT, OUTPUT / "busybox-pic-link.log")
    conversion = [sys.executable, str(ROOT / "tools/mt6261/elf2bflt.py"),
                  str(elf), str(bflt), "--stack-size", "16384", "--xip", "--gotpic"]
    run_logged(conversion, ROOT, OUTPUT / "busybox-pic-convert.log")
    run_logged([sys.executable, str(ROOT / "tools/mt6261/audit_armv5te_bflt.py"),
                str(elf), "--bflt", str(bflt)], ROOT,
               OUTPUT / "busybox-pic-isa-audit.log")
    audit_command = [sys.executable, str(ROOT / "tools/mt6261/audit_bflt.py"),
                     str(bflt), "--min-stack-bytes", "16384"]
    audit = run_logged(audit_command, ROOT, OUTPUT / "busybox-pic-audit.log")

    report = {
        "schema": "lavos-busybox-pic-xip-feasibility-v1",
        "attempted": True,
        "build_succeeded": True,
        "actual_guest_execution": False,
        "physical_hardware_verified": False,
        "conventional_toolchain_modified": False,
        "physical_nor_touched": False,
        "source": "build/toolchain-nommu/busybox-1.36.1",
        "source_config_sha256": config_sha,
        "feature_prefer_applets": prefer_applets,
        "feature_sh_standalone": standalone_shell,
        "isolated_pic_libc_sha256": profile["libc_archive_sha256"],
        "compiler_flags": extra_cflags,
        "make_unstripped_returncode": make_result.returncode,
        "make_log_tail": command_text(OUTPUT / "busybox-pic-compile.log"),
        "elf": {"path": elf.relative_to(ROOT).as_posix(), "bytes": elf.stat().st_size,
                "sha256": digest(elf)},
        "bflt": {"path": bflt.relative_to(ROOT).as_posix(), "bytes": bflt.stat().st_size,
                 "sha256": digest(bflt)},
        "audit_log": command_text(OUTPUT / "busybox-pic-audit.log"),
        "next_gate": "Package into deterministic virtual NOR ROMFS and execute an applet through actual Linux before any physical consideration.",
    }
    (OUTPUT / "busybox-pic-xip-feasibility.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, default=min(os.cpu_count() or 1, 4))
    parser.add_argument("--prefer-applets", action="store_true",
                        help="prefer in-BusyBox applets for the GOTPIC shell workload")
    parser.add_argument("--standalone-shell", action="store_true",
                        help="re-exec Hush applets from the direct-NOR GOTPIC payload")
    args = parser.parse_args()
    if args.jobs <= 0:
        parser.error("jobs must be positive")
    try:
        report = build(args.jobs, args.prefer_applets, args.standalone_shell)
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        failure = {
            "schema": "lavos-busybox-pic-xip-feasibility-v1",
            "attempted": True,
            "build_succeeded": False,
            "actual_guest_execution": False,
            "physical_hardware_verified": False,
            "conventional_toolchain_modified": False,
            "physical_nor_touched": False,
            "failure": str(exc),
            "compile_log_tail": command_text(OUTPUT / "busybox-pic-compile.log"),
            "link_log_tail": command_text(OUTPUT / "busybox-pic-link.log"),
            "convert_log_tail": command_text(OUTPUT / "busybox-pic-convert.log"),
        }
        OUTPUT.mkdir(parents=True, exist_ok=True)
        (OUTPUT / "busybox-pic-xip-feasibility.json").write_text(
            json.dumps(failure, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(json.dumps(failure, indent=2))
        return 1
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
