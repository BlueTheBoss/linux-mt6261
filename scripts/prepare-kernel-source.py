#!/usr/bin/env python3
"""Export the pinned, clean upstream tree and apply the tracked patch series."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def read_lock(path: Path) -> dict[str, str]:
    return dict(line.split("=", 1) for line in path.read_text().splitlines() if line and not line.startswith("#"))


def main() -> None:
    source = Path(os.environ.get("KERNEL_SRC", ROOT / "build/linux-3.18.140")).resolve()
    destination = Path(os.environ.get("PREPARED_SRC", ROOT / "build/prepared/linux-3.18.140")).resolve()
    lock = read_lock(ROOT / "sources/kernel.lock")
    commit = lock["commit"]
    if subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip() != commit:
        raise SystemExit("kernel source is not at the pinned commit")
    if subprocess.check_output(["git", "-C", str(source), "status", "--porcelain"], text=True).strip():
        raise SystemExit("kernel source is dirty; keep modifications in patches/")

    listed = []
    series = ROOT / "patches/series"
    for line in series.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            listed.append(ROOT / "patches" / line)
    digest = hashlib.sha256()
    digest.update(commit.encode())
    for patch in listed:
        digest.update(patch.name.encode())
        digest.update(patch.read_bytes())
    stamp_value = digest.hexdigest()
    stamp = destination / ".mt6261-prepared"
    if stamp.is_file() and stamp.read_text().strip() == stamp_value:
        print(f"Prepared kernel is current: {destination}")
        return

    allowed_parents = ((ROOT / "build").resolve(), Path("/tmp").resolve())
    if not any(parent in destination.parents for parent in allowed_parents):
        raise SystemExit("refusing to replace prepared source outside build/ or /tmp/")
    if destination.exists() and not stamp.is_file():
        raise SystemExit("prepared source destination already exists without a preparation stamp")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        tree = Path(temp) / "kernel"
        tree.mkdir()
        with subprocess.Popen(
            ["git", "-C", str(source), "archive", "--format=tar", commit],
            stdout=subprocess.PIPE,
        ) as archive:
            assert archive.stdout is not None
            with tarfile.open(fileobj=archive.stdout, mode="r|") as tf:
                tf.extractall(tree, filter="data")
            if archive.wait() != 0:
                raise SystemExit("git archive failed")

        for patch in listed:
            with patch.open("rb") as stream:
                subprocess.run(
                    ["patch", "-p1", "--batch", "--forward", "--fuzz=0"],
                    cwd=tree, stdin=stream, check=True,
                )
            print(f"Applied {patch.relative_to(ROOT)}")
        # Archive members carry the upstream commit time. Refresh them so
        # Kbuild notices a patch removal when reusing an output directory.
        for directory, _, files in os.walk(tree):
            for name in files:
                os.utime(Path(directory) / name, follow_symlinks=False)
        (tree / stamp.name).write_text(stamp_value + "\n")
        if destination.exists():
            shutil.rmtree(destination)
        tree.rename(destination)



if __name__ == "__main__":
    main()
