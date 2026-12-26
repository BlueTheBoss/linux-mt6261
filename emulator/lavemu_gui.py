#!/usr/bin/env python3
"""Launch the optional PySide6 interactive PC frontend for LavEmu."""

import argparse
from pathlib import Path
import sys

EMULATOR_ROOT = Path(__file__).resolve().parent
if str(EMULATOR_ROOT) not in sys.path:
    sys.path.insert(0, str(EMULATOR_ROOT))

from lavemu.frontend import run_frontend  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", help="optional raw ARM Linux Image to prefill")
    args = parser.parse_args()
    return run_frontend(args.image)


if __name__ == "__main__":
    raise SystemExit(main())
