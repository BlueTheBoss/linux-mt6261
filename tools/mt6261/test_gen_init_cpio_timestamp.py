#!/usr/bin/env python3
"""Check Linux 3.18 gen_init_cpio reproducible regular-file timestamps."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "build/prepared/linux-3.18.140/usr/gen_init_cpio.c"


class GenInitCpioTimestampTests(unittest.TestCase):
    def test_explicit_timestamp_normalizes_regular_files_only_when_requested(self):
        if not SOURCE.is_file():
            self.fail("run `make prepare-kernel` before this test")

        with tempfile.TemporaryDirectory(prefix="lavos-gen-init-cpio-") as tmp:
            work = Path(tmp)
            binary = work / "gen_init_cpio"
            payload = work / "payload"
            listing = work / "initramfs.list"
            payload.write_bytes(b"timestamp fixture\0payload\n")
            listing.write_text(f"file /fixture {payload} 0644 0 0\n")
            subprocess.run(
                [os.environ.get("HOSTCC", "gcc"), "-O2", str(SOURCE), "-o", str(binary)],
                check=True,
            )

            def archive(timestamp: str | None) -> bytes:
                command = [str(binary)]
                if timestamp is not None:
                    command.extend(["-t", timestamp])
                command.append(str(listing))
                return subprocess.check_output(command)

            os.utime(payload, (1_700_000_000, 1_700_000_000))
            source_time_a = archive(None)
            fixed_time_a = archive("1797984000")
            os.utime(payload, (1_700_001_000, 1_700_001_000))
            source_time_b = archive(None)
            fixed_time_b = archive("1797984000")

        self.assertNotEqual(source_time_a, source_time_b)
        self.assertEqual(fixed_time_a, fixed_time_b)


if __name__ == "__main__":
    unittest.main()
