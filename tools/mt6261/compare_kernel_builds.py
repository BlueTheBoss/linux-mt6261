#!/usr/bin/env python3
"""Compare the outputs that should match across clean MT6261 kernel builds."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys


ARTIFACTS = (
    ".config",
    "usr/initramfs_data.cpio.gz",
    "vmlinux",
    "System.map",
    "arch/arm/boot/Image",
)


def artifact_identity(path: Path) -> dict[str, int | str]:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            size += len(chunk)
            digest.update(chunk)
    return {"bytes": size, "sha256": digest.hexdigest()}


def compare(first: Path, second: Path) -> dict:
    outputs = []
    for directory in (first, second):
        artifacts = {}
        for relative in ARTIFACTS:
            path = directory / relative
            if not path.is_file():
                raise FileNotFoundError(f"missing build artifact: {path}")
            artifacts[relative] = artifact_identity(path)
        outputs.append({"directory": str(directory), "artifacts": artifacts})

    matches = {
        relative: outputs[0]["artifacts"][relative]["sha256"] ==
        outputs[1]["artifacts"][relative]["sha256"]
        for relative in ARTIFACTS
    }
    return {
        "schema": "lavos-kernel-build-comparison-v1",
        "identical": all(matches.values()),
        "artifact_matches": matches,
        "outputs": outputs,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first", type=Path, help="first clean Kbuild output directory")
    parser.add_argument("second", type=Path, help="second clean Kbuild output directory")
    parser.add_argument("--json", type=Path, help="write the comparison report as JSON")
    args = parser.parse_args(argv)
    try:
        report = compare(args.first, args.second)
    except OSError as exc:
        print(f"kernel build comparison failed: {exc}", file=sys.stderr)
        return 2

    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    state = "MATCH" if report["identical"] else "DIFFER"
    print(f"clean kernel build artifacts: {state}")
    for relative, matched in report["artifact_matches"].items():
        print(f"{'MATCH' if matched else 'DIFFER'} {relative}")
    return 0 if report["identical"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
