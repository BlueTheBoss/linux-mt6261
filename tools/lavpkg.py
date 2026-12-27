#!/usr/bin/env python3
"""lavpkg.py - LavOS Stage 5 application packager & manifest validator.

Validates lavos-app-v1 manifest.kv files, rejects path traversal / invalid IDs /
over-budget memory requests, and creates deterministic .lavpkg tar archives.
Note: NOMMU has no hardware memory protection; manifest capabilities are
informational declarations only, not enforced sandboxing.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import tarfile
from pathlib import Path, PurePosixPath

APP_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{2,47}$")
MAX_MEM_KIB = 2048


def parse_manifest_kv(text: str) -> dict[str, str]:
    data: dict[str, str] = {}
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            raise ValueError(f"line {lineno}: missing '='")
        k, v = line.split("=", 1)
        data[k.strip()] = v.strip()
    return data


def validate_manifest(m: dict[str, str]) -> list[str]:
    errors: list[str] = []
    if m.get("format") != "lavos-app-v1":
        errors.append(f"unsupported format: {m.get('format')!r}")
    app_id = m.get("app_id", "")
    if not APP_ID_RE.match(app_id):
        errors.append(f"invalid app_id: {app_id!r}")
    for req in ("name", "version", "entry", "license"):
        if not m.get(req):
            errors.append(f"missing required field: {req}")
    entry = m.get("entry", "")
    if entry:
        rel = PurePosixPath(entry)
        if rel.is_absolute() or ".." in rel.parts:
            errors.append(f"unsafe entry path traversal: {entry!r}")
    mem_str = m.get("memory_limit_kib", "0")
    try:
        mem = int(mem_str)
        if mem < 0 or mem > MAX_MEM_KIB:
            errors.append(f"memory_limit_kib out of bounds (0..{MAX_MEM_KIB}): {mem}")
    except ValueError:
        errors.append(f"invalid memory_limit_kib: {mem_str!r}")
    return errors


def pack(app_dir: Path, out_file: Path) -> dict:
    manifest_path = app_dir / "manifest.kv"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"missing {manifest_path}")
    m = parse_manifest_kv(manifest_path.read_text(encoding="utf-8"))
    errs = validate_manifest(m)
    if errs:
        raise ValueError("manifest validation failed: " + "; ".join(errs))

    out_file.parent.mkdir(parents=True, exist_ok=True)
    files = []
    with tarfile.open(out_file, "w") as tf:
        for p in sorted(app_dir.rglob("*")):
            if p.is_file():
                arcname = f"{m['app_id']}/{p.relative_to(app_dir).as_posix()}"
                tf.add(p, arcname=arcname)
                files.append({
                    "path": arcname,
                    "size": p.stat().st_size,
                    "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
                })
    pkg_sha = hashlib.sha256(out_file.read_bytes()).hexdigest()
    return {
        "app_id": m["app_id"],
        "version": m["version"],
        "package": str(out_file),
        "package_bytes": out_file.stat().st_size,
        "package_sha256": pkg_sha,
        "files": files,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="LavOS Stage 5 application packager")
    sub = parser.add_subparsers(dest="cmd", required=True)

    pv = sub.add_parser("validate", help="validate a manifest.kv file")
    pv.add_argument("manifest")

    pp = sub.add_parser("pack", help="package an app directory into a .lavpkg archive")
    pp.add_argument("app_dir")
    pp.add_argument("-o", "--output", required=True)

    args = parser.parse_args()
    if args.cmd == "validate":
        m = parse_manifest_kv(Path(args.manifest).read_text(encoding="utf-8"))
        errs = validate_manifest(m)
        if errs:
            print(json.dumps({"valid": False, "errors": errs}, indent=2))
            return 1
        print(json.dumps({"valid": True, "manifest": m}, indent=2))
        return 0
    if args.cmd == "pack":
        info = pack(Path(args.app_dir), Path(args.output))
        print(json.dumps(info, indent=2))
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
