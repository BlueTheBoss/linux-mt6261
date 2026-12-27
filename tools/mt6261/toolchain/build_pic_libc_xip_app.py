#!/usr/bin/env python3
"""Build a static PIC/GOTPIC libc-linked bFLT for the virtual NOR fixture."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/mt6261"))
import audit_bflt  # noqa: E402


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(65536), b""):
            digest.update(block)
    return digest.hexdigest()


def run(command: list[str], cwd: Path) -> None:
    subprocess.run(command, cwd=cwd, check=True)


def build(output: Path) -> dict:
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    profile_path = ROOT / "build/toolchain-nommu/pic-profile/profile.json"
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    sysroot = ROOT / profile["sysroot"]
    libc = ROOT / profile["libc_archive"]
    if sha256(libc) != profile["libc_archive_sha256"]:
        raise ValueError("isolated PIC libc archive does not match its profile manifest")
    if (profile.get("pic_register") != "r10" or
            "-msingle-pic-base" not in profile.get("compiler_flags", "") or
            "-mpic-register=r10" not in profile.get("compiler_flags", "")):
        raise ValueError("PIC uClibc profile does not declare the Linux NOMMU r10 ABI")

    compiler = "arm-none-eabi-gcc"
    common = [compiler, "-march=armv5te", "-marm", "-msoft-float",
              "-fPIC", "-mno-pic-data-is-text-relative", "-msingle-pic-base",
              "-mpic-register=r10", "-Os",
              "-fno-stack-protector", "-mno-thumb-interwork"]
    app_obj = output / "app_xip_pic_libc.o"
    crt_obj = output / "lavos_crt0_pic.o"
    elf = output / "app_xip_pic_libc.elf"
    bflt = output / "app_xip_pic_libc.bflt"
    run(common + ["-I", str(sysroot / "usr/include"), "-fno-unwind-tables",
                  "-fno-asynchronous-unwind-tables", "-c",
                  str(ROOT / "tools/mt6261/userspace/app_xip_pic_libc.c"),
                  "-o", str(app_obj)], ROOT)
    run(common + ["-c", str(ROOT / "tools/mt6261/userspace/lavos_crt0_pic.S"),
                  "-o", str(crt_obj)], ROOT)
    libgcc = subprocess.check_output(
        [compiler, "-march=armv5te", "-marm", "-msoft-float",
         "-print-libgcc-file-name"], text=True).strip()
    # The ROMFS data offset is deterministic for this path. Text is linked at
    # the same address where the virtual NOR fixture maps it, allowing only
    # same-text absolute references to remain immutable in NOR.
    run(["arm-none-eabi-ld", "-q", "--defsym=__xip_base=0x10191140",
         "-T", str(ROOT / "tools/mt6261/bflt_pic.ld"),
         "-o", str(elf), str(crt_obj), str(app_obj), "--start-group",
         str(libc), libgcc, "--end-group"], ROOT)
    run([sys.executable, str(ROOT / "tools/mt6261/elf2bflt.py"), str(elf),
         str(bflt), "--stack-size", "8192", "--xip", "--gotpic"], ROOT)
    audit = audit_bflt.parse_bflt_header(bflt.read_bytes())
    if not (audit["flags"] & audit_bflt.BFLT_FLAG_GOTPIC) or audit["flags"] & audit_bflt.BFLT_FLAG_RAM:
        raise ValueError("converted application is not immutable GOTPIC XIP")
    report = {
        "schema": "lavos-pic-libc-xip-bflt-v1",
        "hardware_verified": False,
        "accepted": False,
        "pic_profile": str(profile_path.relative_to(ROOT)),
        "pic_libc_sha256": profile["libc_archive_sha256"],
        "got_register": "r10",
        "got_base_contract": "Linux 3.18 ARM NOMMU start_thread: r10 = mm->start_data",
        "compiler": subprocess.check_output([compiler, "--version"], text=True).splitlines()[0],
        "application_source": "tools/mt6261/userspace/app_xip_pic_libc.c",
        "crt_source": "tools/mt6261/userspace/lavos_crt0_pic.S",
        "linker_script": "tools/mt6261/bflt_pic.ld",
        "elf": str(elf.relative_to(ROOT)),
        "bflt": str(bflt.relative_to(ROOT)),
        "size_bytes": bflt.stat().st_size,
        "sha256": sha256(bflt),
        "text_bytes": audit["text_size"],
        "data_bytes_including_got": audit["data_size"],
        "bss_bytes": audit["bss_size"],
        "relocation_count": audit["reloc_count"],
        "flags": "0x%02x" % audit["flags"],
        "validation": "host linked/audited; actual Linux guest execution is in docs/evidence/optimization/application-xip-nor-guest.json; physical acceptance remains pending",
    }
    (output / "pic-libc-manifest.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        result = build(args.output)
    except (OSError, subprocess.CalledProcessError, ValueError) as exc:
        print("PIC libc XIP application build failed: " + str(exc), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
