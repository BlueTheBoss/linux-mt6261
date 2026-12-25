import json
import struct
import tempfile
import unittest
from pathlib import Path

from unicorn.arm_const import UC_ARM_REG_R0

from lavemu.cpu import ArmCpu
from lavemu.memory import AddressSpace, MemoryFault, Region


class MemoryTests(unittest.TestCase):
    def test_machine_spec_evidence_sources_exist(self):
        root = Path(__file__).resolve().parents[2]
        spec = json.loads((root / "docs/hardware/mt6261-spec.json").read_text())
        allowed = set(spec["target"]["evidence_policy"])
        for section in ("memory_regions", "registers", "interrupt_sources"):
            for item in spec[section]:
                self.assertIn(item["evidence"], allowed, item["name"])
                sources = item.get("sources", [])
                if item.get("source"):
                    sources.extend(part.strip() for part in item["source"].split(";"))
                for source in sources:
                    path = source.split(":", 1)[0]
                    self.assertTrue((root / path).is_file(),
                                    "%s source missing for %s" % (path, item["name"]))

    def test_target_regions_and_bounds(self):
        memory = AddressSpace.mt6261()
        self.assertEqual(memory.locate(0x003fffff)[0].name, "psram")
        self.assertEqual(memory.locate(0x7000afff)[0].name, "sysram")
        with self.assertRaises(MemoryFault):
            memory.locate(0x00400000)
        with self.assertRaises(MemoryFault):
            memory.locate(0x7000afff, 2)

    def test_nor_is_read_only_and_erased(self):
        memory = AddressSpace.mt6261()
        self.assertEqual(memory.read(0x10000000, 4), b"\xff" * 4)
        with self.assertRaises(MemoryFault):
            memory.write(0x10000000, b"x")

    def test_exact_sized_virtual_nor_xip_executes_actual_arm_code(self):
        with tempfile.TemporaryDirectory() as directory:
            image = Path(directory) / "virtual-nor.img"
            with image.open("wb") as stream:
                stream.truncate(0x00400000)
                stream.seek(0)
                stream.write(struct.pack("<I", 0xE3A00042))  # mov r0, #0x42
            memory = AddressSpace.mt6261(image)
            cpu = ArmCpu(memory=memory)
            cpu.run(0x10000000, count=1)
            self.assertEqual(cpu.reg(UC_ARM_REG_R0), 0x42)
            with self.assertRaises(MemoryFault):
                memory.write(0x10000000, b"\x00")

    def test_virtual_nor_overlay_is_a_read_only_guest_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            image = Path(directory) / "virtual-nor.img"
            overlay = Path(directory) / "virtual-nor.overlay"
            with image.open("wb") as stream:
                stream.write(b"\xff" * 0x00400000)
            from lavemu.nor import VirtualNorImage
            with VirtualNorImage(image, 0x00400000, 0x1000, 0x100, overlay) as nor:
                nor.program(0x120, b"\x7f\x00")
            memory = AddressSpace.mt6261(image, overlay, 0x1000, 0x100)
            self.assertEqual(memory.read(0x10000120, 2), b"\x7f\x00")
            with self.assertRaises(MemoryFault):
                memory.write(0x10000120, b"\x00")

    def test_xip_snapshot_does_not_create_or_follow_overlay_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            image = Path(directory) / "virtual-nor.img"
            missing_overlay = Path(directory) / "missing.overlay"
            with image.open("wb") as stream:
                stream.write(b"\xff" * 0x00400000)
            with self.assertRaisesRegex(MemoryFault, "already exist"):
                AddressSpace.mt6261(image, missing_overlay, 0x1000, 0x100)
            self.assertFalse(missing_overlay.exists())
            symlink = Path(directory) / "symlink.overlay"
            symlink.symlink_to(image)
            with self.assertRaisesRegex(MemoryFault, "regular file"):
                AddressSpace.mt6261(image, symlink, 0x1000, 0x100)

    def test_overlaps_rejected(self):
        with self.assertRaises(ValueError):
            AddressSpace([Region("a", 0, 8, True, True),
                          Region("b", 7, 8, True, True)])


if __name__ == "__main__":
    unittest.main()
