#!/usr/bin/env python3
"""Host tests for read-only explicit NOR layout manifest validation."""

import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SPEC = importlib.util.spec_from_file_location(
    "flash_layout_audit", Path(__file__).with_name("flash_layout_audit.py"))
layout_audit = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(layout_audit)


class FlashLayoutAuditTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "candidate.bin").write_bytes(b"candidate")
        self.manifest = {
            "format": "lavos-nor-layout-v1",
            "device": {"capacity_bytes": 1024, "evidence_state": "reported",
                       "evidence": "synthetic test fixture"},
            "regions": [
                {"name": "boot", "offset": 0, "length": 128,
                 "evidence_state": "reported", "evidence": "fixture"},
                {"name": "slot", "offset": 128, "length": 512,
                 "evidence_state": "reported", "evidence": "fixture"}],
            "placements": [{"name": "candidate", "path": "candidate.bin",
                            "region": "slot", "offset": 256}],
        }
        self.path = self.root / "layout.json"
        self.write()

    def tearDown(self):
        self.tmp.cleanup()

    def write(self):
        self.path.write_text(json.dumps(self.manifest), encoding="utf-8")

    def test_reports_explicit_layout_and_never_marks_installation_ready(self):
        result = layout_audit.audit_manifest(self.path)
        self.assertTrue(result["structurally_valid"])
        self.assertFalse(result["layout_evidence_complete"])
        self.assertFalse(result["installation_ready"])
        self.assertEqual(result["unmapped_bytes"], 384)
        self.assertEqual(result["placements"][0]["length"], 9)

    def test_rejects_overlapping_regions(self):
        self.manifest["regions"][1]["offset"] = 127
        self.write()
        with self.assertRaisesRegex(ValueError, "overlap"):
            layout_audit.audit_manifest(self.path)

    def test_rejects_region_past_capacity(self):
        self.manifest["regions"][1]["length"] = 897
        self.write()
        with self.assertRaisesRegex(ValueError, "capacity"):
            layout_audit.audit_manifest(self.path)

    def test_rejects_placement_outside_assigned_region(self):
        self.manifest["placements"][0]["offset"] = 635
        self.write()
        with self.assertRaisesRegex(ValueError, "does not fit"):
            layout_audit.audit_manifest(self.path)

    def test_rejects_overlapping_placements(self):
        self.manifest["placements"].append(
            {"name": "second", "path": "candidate.bin", "region": "slot",
             "offset": 260})
        self.write()
        with self.assertRaisesRegex(ValueError, "placements .* overlap"):
            layout_audit.audit_manifest(self.path)

    def test_rejects_path_escape(self):
        (self.root.parent / "outside.bin").write_bytes(b"x")
        self.manifest["placements"][0]["path"] = "../outside.bin"
        self.write()
        with self.assertRaisesRegex(ValueError, "escapes"):
            layout_audit.audit_manifest(self.path)

    def test_verified_sources_are_reported_without_claiming_install_readiness(self):
        self.manifest["device"]["evidence_state"] = "verified"
        for region in self.manifest["regions"]:
            region["evidence_state"] = "verified"
        self.write()
        result = layout_audit.audit_manifest(self.path)
        self.assertTrue(result["layout_evidence_complete"])
        self.assertFalse(result["installation_ready"])

    def test_cli_can_require_verified_sources(self):
        result = subprocess.run(
            [sys.executable, str(Path(__file__).with_name("flash_layout_audit.py")),
             "--require-verified-evidence", str(self.path)],
            text=True, capture_output=True, check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("reported or unknown", result.stderr)

    def test_legacy_reported_fixture_is_never_installation_ready(self):
        fixture = (Path(__file__).resolve().parents[2] /
                   "docs/hardware/fixtures/legacy-reported-nor-map.json")
        result = layout_audit.audit_manifest(fixture)
        self.assertEqual(result["capacity_bytes"], 4 * 1024 * 1024)
        self.assertEqual(result["unmapped_bytes"], 0)
        self.assertFalse(result["layout_evidence_complete"])
        self.assertFalse(result["installation_ready"])
        cli = subprocess.run(
            [sys.executable, str(Path(__file__).with_name("flash_layout_audit.py")),
             "--require-verified-evidence", str(fixture)],
            text=True, capture_output=True, check=False)
        self.assertNotEqual(cli.returncode, 0)
        self.assertIn("reported or unknown", cli.stderr)


if __name__ == "__main__":
    unittest.main()
