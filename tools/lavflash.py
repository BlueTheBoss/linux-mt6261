#!/usr/bin/env python3
"""Launch the LavFlash terminal UI or its headless inspection commands."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from lavflash.core import discover_images, resolve_manifest_artifact, state_for_devices, usb_devices  # noqa: E402
from lavflash.tui import run_tui  # noqa: E402
from lavflash.display import convert_capture  # noqa: E402


PROFILE_ALIASES = {
    "f": "profile-f-perf",
    "f-next": "profile-f-next",
    "g": "profile-g-slob",
    "d": "profile-d-xip",
}


def main() -> int:
    parser = argparse.ArgumentParser(description="LavFlash MT6261 RAM development TUI")
    parser.add_argument("--out-root", type=Path, default=ROOT / "build/out",
                        help="directory containing audited build outputs")
    parser.add_argument("--persistent-gfh", type=Path, default=None,
                        help="explicit persistent GFH image path for NOR flashing")
    parser.add_argument("--profile", type=str, default=None,
                        help="manifest profile key or shorthand (f, f-next, g, d)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--list-images", action="store_true",
                      help="list discovered image metadata without opening curses")
    mode.add_argument("--device-status", action="store_true",
                      help="report USB enumeration only; does not handshake")
    mode.add_argument("--convert-frame", type=Path, metavar="CAPTURE",
                      help="validate a captured LAFR frame and write a PPM preview")
    parser.add_argument("--ppm-output", type=Path,
                        help="PPM destination for --convert-frame")
    args = parser.parse_args()
    if args.list_images:
        records = discover_images(args.out_root)
        if not records:
            print(f"No Image files under {args.out_root}")
            return 1
        for image in records:
            state = "AUDIT OK" if image.valid else "REJECTED"
            print(f"{state:9} {image.build_dir.name:36} {image.image_size:>9} B  {image.reason}")
            if image.valid:
                print(f"          SHA-256 {image.image_sha256}")
                print(f"          package {image.package_size} B; SYSRAM {image.stage_size} B; "
                      f"features: {', '.join(image.features) or 'none detected'}")
        return 0
    if args.device_status:
        print(state_for_devices(usb_devices()))
        print("USB enumeration does not prove BootROM handshake or Linux execution.")
        return 0
    if args.convert_frame:
        if args.ppm_output is None:
            parser.error("--convert-frame requires --ppm-output")
        try:
            result = convert_capture(args.convert_frame, args.ppm_output)
        except (OSError, ValueError) as exc:
            print(f"frame capture rejected: {exc}", file=sys.stderr)
            return 1
        print(f"validated RGB565 capture -> {args.ppm_output} ({result['ppm_bytes']} bytes)")
        print("The PPM represents framebuffer pixels submitted by Linux, not optical panel measurement.")
        return 0
    try:
        if args.persistent_gfh is not None:
            gfh_path = args.persistent_gfh.resolve()
        elif args.profile is not None:
            key = PROFILE_ALIASES.get(args.profile.lower(), args.profile)
            gfh_path, _ = resolve_manifest_artifact(name=key)
        else:
            gfh_path = None
        run_tui(args.out_root.resolve(), persistent_gfh=gfh_path)
    except ValueError as exc:
        print(f"LavFlash manifest error: {exc}", file=sys.stderr)
        return 1
    except (curses.error, OSError) as exc:
        print(f"LavFlash could not start its terminal UI: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    import curses
    raise SystemExit(main())
