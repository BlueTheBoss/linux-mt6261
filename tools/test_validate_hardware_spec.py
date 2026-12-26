import copy
import json
from pathlib import Path
import unittest

from tools.validate_hardware_spec import validate


ROOT = Path(__file__).resolve().parents[1]


class HardwareSpecValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = json.loads((ROOT / "docs/hardware/mt6261-spec.json").read_text())

    def test_repository_spec_and_local_sources_validate(self):
        self.assertEqual(validate(self.spec, ROOT), [])

    def test_invalid_evidence_label_is_rejected(self):
        spec = copy.deepcopy(self.spec)
        spec["registers"][0]["evidence"] = "JUST_GUESSING"
        self.assertTrue(any("evidence" in error for error in validate(spec, ROOT)))

    def test_overlapping_physical_regions_are_rejected(self):
        spec = copy.deepcopy(self.spec)
        spec["memory_regions"].append({
            "name": "bad_overlap", "base": "0x70001000", "size": "0x1000",
            "kind": "ram", "evidence": "UNKNOWN", "sources": ["README.md"]})
        self.assertTrue(any("overlap" in error for error in validate(spec, ROOT)))

    def test_configured_ram_must_fit_physical_ram(self):
        spec = copy.deepcopy(self.spec)
        span = next(item for item in spec["memory_regions"]
                    if item["kind"] == "configured_ram_span")
        span["base"] = "0x70000000"
        self.assertTrue(any("not contained" in error for error in validate(spec, ROOT)))

    def test_unaligned_register_and_missing_source_are_rejected(self):
        spec = copy.deepcopy(self.spec)
        spec["registers"][0]["address"] = "0xA0510001"
        spec["registers"][0]["source"] = "not-a-real-source.h"
        errors = validate(spec, ROOT)
        self.assertTrue(any("not aligned" in error for error in errors))
        self.assertTrue(any("source does not exist" in error for error in errors))

    def test_every_register_has_explicit_provenance_and_unknowns(self):
        for register in self.spec["registers"]:
            detail = register["register_detail"]
            self.assertEqual(detail["access_width_bits"], register["width_bits"])
            self.assertTrue(detail["reset_behavior"]["status"])
            self.assertTrue(detail["bit_definitions"]["detail"])
            self.assertTrue(detail["read_semantics"]["detail"])
            self.assertTrue(detail["write_semantics"]["detail"])
            self.assertTrue(detail["source_provenance"])
            self.assertTrue(detail["physical_evidence"]["status"])
            self.assertTrue(detail["emulator_assumptions"]["detail"])
            self.assertTrue(detail["unresolved_semantics"])

    def test_register_width_detail_must_match_top_level_width(self):
        spec = copy.deepcopy(self.spec)
        spec["registers"][0]["register_detail"]["access_width_bits"] = 16
        errors = validate(spec, ROOT)
        self.assertTrue(any("access_width_bits" in error for error in errors))

    def test_missing_emulator_assumption_is_rejected(self):
        spec = copy.deepcopy(self.spec)
        del spec["registers"][0]["register_detail"]["emulator_assumptions"]
        errors = validate(spec, ROOT)
        self.assertTrue(any("emulator_assumptions" in error for error in errors))


if __name__ == "__main__":
    unittest.main()
