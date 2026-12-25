"""Execute the freestanding LXF1 wire-transfer probe as actual ARM code."""

import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest

from lavemu.cpu import ArmCpu


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "userspace/lavxfer"
CODE_BASE = 0x00200000
RESULT_ADDRESS = 0x00202000
PASS_MARKER = 0x4c580000


class LavxferArmExecutionTests(unittest.TestCase):
    def test_armv4t_wire_dispatch_and_file_transaction_execute(self):
        prefix = os.environ.get("ARM_CROSS_COMPILE", "arm-none-eabi-")
        compiler = shutil.which(prefix + "gcc")
        objcopy = shutil.which(prefix + "objcopy")
        if not compiler or not objcopy:
            self.skipTest("ARM bare-metal compiler and objcopy are unavailable")

        with tempfile.TemporaryDirectory(prefix="lavxfer-arm-") as temporary:
            temporary = Path(temporary)
            elf = temporary / "probe.elf"
            image = temporary / "probe.bin"
            command = [
                compiler, "-std=c99", "-Os", "-Wall", "-Wextra", "-Werror",
                "-march=armv4t", "-mtune=arm7tdmi", "-marm", "-ffreestanding",
                "-fno-builtin", "-fno-pic", "-fno-pie", "-nostdlib",
                "-Wl,--build-id=none", "-Wl,--gc-sections",
                "-Wl,-T," + str(SOURCE / "arm_probe.ld"),
                str(SOURCE / "arm_start.S"), str(SOURCE / "lavxfer.c"),
                str(SOURCE / "file_txn.c"),
                str(SOURCE / "transfer.c"),
                str(SOURCE / "arm_probe.c"),
                "-o", str(elf),
            ]
            subprocess.run(command, cwd=ROOT, check=True, capture_output=True,
                           text=True)
            subprocess.run([objcopy, "-O", "binary", str(elf), str(image)],
                           cwd=ROOT, check=True, capture_output=True, text=True)
            code = image.read_bytes()
            self.assertGreater(len(code), 0)
            self.assertLess(RESULT_ADDRESS - CODE_BASE, len(code))
            self.assertLess(len(code), 0x10000)

            cpu = ArmCpu(sample_every=0)
            cpu.write(CODE_BASE, code)
            cpu.run(CODE_BASE, count=100000)
            marker, = struct.unpack("<I", cpu.read(RESULT_ADDRESS, 4))
            self.assertEqual(marker, PASS_MARKER)


if __name__ == "__main__":
    unittest.main()
