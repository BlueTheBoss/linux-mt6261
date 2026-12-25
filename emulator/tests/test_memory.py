import json
import unittest
from pathlib import Path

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

    def test_overlaps_rejected(self):
        with self.assertRaises(ValueError):
            AddressSpace([Region("a", 0, 8, True, True),
                          Region("b", 7, 8, True, True)])


if __name__ == "__main__":
    unittest.main()
