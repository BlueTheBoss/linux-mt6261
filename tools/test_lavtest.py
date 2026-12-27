"""Host unit tests for tools/lavtest.py."""

import json
import contextlib
import io
import hashlib
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import lavtest  # noqa: E402
from tools.mt6261.run_lavtest_guest_e2e import collect_guest_results  # noqa: E402


class LavTestRunnerTests(unittest.TestCase):
    def test_parse_lavtest_line(self):
        rec = lavtest.parse_lavtest_line("LAVTEST|HW-04|OPT-07|PASS|fb_rect_test PASS")
        self.assertEqual(rec["id"], "HW-04")
        self.assertEqual(rec["state"], "PASS")
        self.assertIsNone(lavtest.parse_lavtest_line("unrelated serial noise"))

    def test_v2_protocol_pairing_and_identity(self):
        start = "LAVTEST|2|s123|HW-03|LIBC-01|HW-A|" + "a" * 64 + "|start|IN_PROGRESS|10|0|started||||actual_linux_guest"
        done = "LAVTEST|2|s123|HW-03|LIBC-01|HW-A|" + "a" * 64 + "|complete|PASS|10|12|format ok|cases=5||none|actual_linux_guest"
        rows = lavtest.parse_protocol_batch([start, done], "s123", "HW-A", "a" * 64)
        self.assertEqual(rows[0]["id"], "HW-03")
        self.assertEqual(rows[0]["measurements"], "cases=5")

    def test_protocol_rejects_malformed_duplicate_truncated_and_unexpected(self):
        start = "LAVTEST|2|s123|HW-03|LIBC-01|HW-A|" + "a" * 64 + "|start|IN_PROGRESS|10|0|started||||actual_linux_guest"
        done = "LAVTEST|2|s123|HW-03|LIBC-01|HW-A|" + "a" * 64 + "|complete|PASS|10|12|format ok|cases=5||none|actual_linux_guest"
        with self.assertRaises(lavtest.ProtocolError):
            lavtest.parse_lavtest_line("LAVTEST|2|truncated")
        with self.assertRaises(lavtest.ProtocolError):
            lavtest.parse_protocol_batch([start, start, done])
        with self.assertRaises(lavtest.ProtocolError):
            lavtest.parse_protocol_batch([start])
        with self.assertRaises(lavtest.ProtocolError):
            lavtest.parse_protocol_batch([start, done], expected_session="other")

    def test_guest_e2e_keeps_aborted_state_for_truncated_native_result(self):
        artifact = "a" * 64
        start = (f"LAVTEST|2|s123|HW-03|LIBC-01|HW-A|{artifact}|start|"
                 "IN_PROGRESS|10|0|diagnostic started|||not_started|actual_linux_guest")
        rows, failure = collect_guest_results(start, ["libc"], "s123", artifact)
        self.assertIn("truncated result stream", failure)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["state"], "ABORTED")
        self.assertEqual(rows[0]["started_ms"], 10)
        self.assertEqual(rows[0]["validation"], "actual_linux_guest")

    def test_serial_bridge_runs_prompt_command_cycle(self):
        with tempfile.TemporaryDirectory() as td:
            bridge = Path(td) / "fake_usb_bridge"
            bridge.write_text(
                "#!/usr/bin/env python3\n"
                "import os, sys\n"
                "os.write(1, b'LavOS shell ready\\r\\n lavos# ')\n"
                "while True:\n"
                " data = os.read(0, 256)\n"
                " if not data: break\n"
                " if b'\\r' in data: os.write(1, b'command-ok\\r\\n lavos# ')\n",
                encoding="utf-8",
            )
            bridge.chmod(0o755)
            with lavtest.SerialBridge(bridge, timeout=2) as serial:
                self.assertIn(b"lavos# ", serial.wait_prompt(timeout=2))
                response = serial.command("help", timeout=2)
                self.assertIn(b"command-ok", response)

    def test_serial_bridge_timeout_and_disconnect_are_distinct(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            timeout_bridge = root / "timeout_bridge"
            timeout_bridge.write_text(
                "#!/usr/bin/env python3\n"
                "import os, time\n"
                "os.write(1, b'lavos# ')\n"
                "os.read(0, 256)\n"
                "time.sleep(5)\n", encoding="utf-8")
            timeout_bridge.chmod(0o755)
            with lavtest.SerialBridge(timeout_bridge, timeout=0.1) as serial:
                serial.wait_prompt(timeout=1)
                with self.assertRaises(TimeoutError):
                    serial.command("exec /bin/lavtest run libc", timeout=0.1)

            disconnect_bridge = root / "disconnect_bridge"
            disconnect_bridge.write_text(
                "#!/usr/bin/env python3\n"
                "import os\n"
                "os.write(1, b'lavos# ')\n", encoding="utf-8")
            disconnect_bridge.chmod(0o755)
            with lavtest.SerialBridge(disconnect_bridge, timeout=1) as serial:
                serial.wait_prompt(timeout=1)
                with self.assertRaises(ConnectionError):
                    serial.command("exec /bin/lavtest run libc", timeout=1)

    def test_serial_bridge_detects_gadget_disappearance(self):
        with tempfile.TemporaryDirectory() as td:
            bridge = Path(td) / "waiting_bridge"
            bridge.write_text(
                "#!/usr/bin/env python3\n"
                "import os, time\n"
                "time.sleep(5)\n", encoding="utf-8")
            bridge.chmod(0o755)
            with mock.patch.object(lavtest, "usb_gadget_present", return_value=False):
                with lavtest.SerialBridge(bridge, timeout=1, require_usb_device=True) as serial:
                    with self.assertRaisesRegex(ConnectionError, "gadget disconnected"):
                        serial.wait_prompt(timeout=1)

    def _fake_bridge(self, root: Path) -> tuple[Path, Path]:
        bridge = root / "fake_usb_bridge"
        command_log = root / "commands.txt"
        source = f'''#!/usr/bin/env python3
import os, shlex
log_path = {str(command_log)!r}
os.write(1, b"LavOS shell ready\\r\\n lavos# ")
targets = {{"boot": ("HW-01", "S1-01"), "memory": ("HW-02", "S3-15"),
           "libc": ("HW-03", "LIBC-01"), "lcd": ("HW-04", "OPT-07"),
           "keypad": ("HW-06", "S1-08"), "led": ("HW-07", "S1-09"),
           "rtc": ("HW-08", "S1-10"), "battery": ("HW-09", "S1-11"),
           "usb": ("HW-10", "S1-05"), "mmc": ("HW-11", "S1-11"),
           "lavvm": ("HW-12", "S3-14"), "pty": ("HW-13", "S3-15"),
           "timer": ("HW-14", "S1-03"), "stability": ("HW-15", "S1-04")}}
while True:
    data = os.read(0, 512)
    if not data:
        break
    for raw in data.split(b"\\r"):
        if not raw:
            continue
        command = raw.decode("ascii")
        with open(log_path, "a", encoding="utf-8") as stream:
            stream.write(command + "\\n")
        parts = shlex.split(command)
        target = parts[3]
        session = parts[parts.index("-s") + 1]
        profile = parts[parts.index("-p") + 1]
        artifact = parts[parts.index("-a") + 1]
        state = "USER_CONFIRMATION_REQUIRED" if target == "led" else "PASS"
        identities = [("HW-04", "OPT-07"), ("HW-05", "OPT-07")] if target == "lcd" else [targets[target]]
        response = ""
        for test_id, requirement in identities:
            start = f"LAVTEST|2|{{session}}|{{test_id}}|{{requirement}}|{{profile}}|{{artifact}}|start|IN_PROGRESS|10|0|started||||actual_linux_guest\\r\\n"
            done = f"LAVTEST|2|{{session}}|{{test_id}}|{{requirement}}|{{profile}}|{{artifact}}|complete|{{state}}|10|12|{{target}} done|calls=1||none|actual_linux_guest\\r\\n"
            response += start + done
        os.write(1, (response + "lavos# ").encode("ascii"))
'''
        bridge.write_text(source, encoding="utf-8")
        bridge.chmod(0o755)
        return bridge, command_log

    def test_live_session_persists_and_resume_skips_accepted_results(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            artifact = root / "Image"
            artifact.write_bytes(b"reviewed acceptance fixture")
            digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
            manifest_path = root / "manifest.json"
            manifest_path.write_text(json.dumps({
                "schema": "lavos-hardware-acceptance-bundle-v1",
                "profiles": [{"id": "HW-A", "purpose": "fixture", "artifact": "Image",
                              "sha256": digest, "readiness": "READY_FOR_RAM_BOOT",
                              "destructive": False, "approval_required": False}],
            }), encoding="utf-8")
            bridge, command_log = self._fake_bridge(root)
            session_path = root / "sessions" / "s1.json"
            report_root = root / "reports"
            with mock.patch.object(lavtest, "ROOT", root), \
                    mock.patch.object(lavtest, "DEFAULT_REPORT_ROOT", report_root), \
                    mock.patch.object(lavtest, "usb_gadget_present", return_value=True), \
                    contextlib.redirect_stdout(io.StringIO()):
                report, rc = lavtest.run_acceptance(
                    "HW-A", ["libc", "led"], manifest_path, bridge,
                    session_id="s1", session_path=session_path,
                    timeout=2, confirmations=False)
                self.assertEqual(rc, 1, "pending user confirmation must not report success")
                saved = lavtest.load_session(session_path)
                self.assertEqual(saved["results"]["HW-03"]["state"], "PASS")
                self.assertEqual(saved["results"]["HW-07"]["state"], "USER_CONFIRMATION_REQUIRED")
                self.assertEqual(saved["requested_targets"], ["libc", "led"])
                self.assertIsNone(saved["current_test"])
                self.assertIsNone(saved["current_test_started_utc"])
                self.assertEqual(report["counts"]["PASS"], 1)
                self.assertEqual(report["counts"]["USER_CONFIRMATION_REQUIRED"], 1)
                saved["failure"] = "simulated prior transport failure"
                lavtest.save_session(session_path, saved)

                _, resumed_rc = lavtest.run_acceptance(
                    "HW-A", ["libc"], manifest_path, bridge,
                    session_id="s1", session_path=session_path,
                    timeout=2, resume=True, confirmations=False)
                self.assertEqual(resumed_rc, 1)
                resumed = lavtest.load_session(session_path)
                self.assertEqual(resumed["requested_targets"], ["libc", "led"])
                self.assertIsNone(resumed["current_test"])
                self.assertIsNone(resumed["current_test_started_utc"])
                self.assertNotIn("failure", resumed)
                self.assertNotIn("HOST-RUNNER", resumed["results"])
            commands = command_log.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(commands), 3)
            self.assertEqual(sum(" run libc " in command for command in commands), 1)
            self.assertEqual(sum(" run led " in command for command in commands), 2)
            for name in ("report.json", "report.md", "measurements.csv", "serial.log", "events.jsonl"):
                self.assertTrue((report_root / "s1" / name).is_file(), name)

    def test_lcd_target_accepts_both_result_ids(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            artifact = root / "Image"
            artifact.write_bytes(b"reviewed acceptance fixture")
            digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
            manifest_path = root / "manifest.json"
            manifest_path.write_text(json.dumps({
                "schema": "lavos-hardware-acceptance-bundle-v1",
                "profiles": [{"id": "HW-A", "purpose": "fixture", "artifact": "Image",
                              "sha256": digest, "readiness": "READY_FOR_RAM_BOOT",
                              "destructive": False, "approval_required": False}],
            }), encoding="utf-8")
            bridge, command_log = self._fake_bridge(root)
            session_path = root / "sessions" / "lcd.json"
            with mock.patch.object(lavtest, "ROOT", root), \
                    mock.patch.object(lavtest, "DEFAULT_REPORT_ROOT", root / "reports"), \
                    mock.patch.object(lavtest, "usb_gadget_present", return_value=True), \
                    contextlib.redirect_stdout(io.StringIO()):
                report, rc = lavtest.run_acceptance(
                    "HW-A", ["lcd"], manifest_path, bridge,
                    session_id="lcd1", session_path=session_path,
                    timeout=2, confirmations=False)
            self.assertEqual(rc, 0)
            self.assertEqual(report["total"], 2)
            saved = lavtest.load_session(session_path)
            self.assertEqual(set(saved["results"]), {"HW-04", "HW-05"})
            self.assertEqual(command_log.read_text().count("run lcd"), 1)

    def test_current_test_checkpoint_is_saved_before_transport_then_cleared(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            artifact = root / "Image"
            artifact.write_bytes(b"reviewed acceptance fixture")
            digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
            manifest_path = root / "manifest.json"
            manifest_path.write_text(json.dumps({
                "schema": "lavos-hardware-acceptance-bundle-v1",
                "profiles": [{"id": "HW-A", "purpose": "fixture", "artifact": "Image",
                              "sha256": digest, "readiness": "READY_FOR_RAM_BOOT",
                              "destructive": False, "approval_required": False}],
            }), encoding="utf-8")
            session_path = root / "sessions" / "s2.json"
            report_root = root / "reports"
            snapshots = []

            class ObservingBridge:
                def __init__(self, bridge_path, timeout=30, require_usb_device=False):
                    self.output = bytearray()

                def __enter__(self):
                    return self

                def wait_prompt(self, timeout=None):
                    return b"lavos# "

                def command(self, command, timeout=None):
                    saved = lavtest.load_session(session_path)
                    snapshots.append((saved["current_test"], saved["current_test_started_utc"]))
                    fields = command.split()
                    session_id = fields[fields.index("-s") + 1]
                    profile_id = fields[fields.index("-p") + 1]
                    artifact_id = fields[fields.index("-a") + 1]
                    start = (f"LAVTEST|2|{session_id}|HW-03|LIBC-01|{profile_id}|{artifact_id}|"
                             "start|IN_PROGRESS|10|0|started||||actual_linux_guest\r\n")
                    done = (f"LAVTEST|2|{session_id}|HW-03|LIBC-01|{profile_id}|{artifact_id}|"
                            "complete|PASS|10|12|libc ok|cases=6||none|actual_linux_guest\r\n")
                    return (start + done + "lavos# ").encode("ascii")

                def __exit__(self, exc_type, exc, tb):
                    return False

            with mock.patch.object(lavtest, "ROOT", root), \
                    mock.patch.object(lavtest, "DEFAULT_REPORT_ROOT", report_root), \
                    mock.patch.object(lavtest, "SerialBridge", ObservingBridge), \
                    contextlib.redirect_stdout(io.StringIO()):
                report, rc = lavtest.run_acceptance(
                    "HW-A", ["libc"], manifest_path, root / "unused-bridge",
                    session_id="s2", session_path=session_path, timeout=2,
                    confirmations=False)
            self.assertEqual(rc, 0)
            self.assertEqual(report["counts"]["PASS"], 1)
            self.assertEqual(snapshots[0][0], "libc")
            self.assertTrue(snapshots[0][1])
            saved = lavtest.load_session(session_path)
            self.assertEqual(saved["requested_targets"], ["libc"])
            self.assertIsNone(saved["current_test"])
            self.assertIsNone(saved["current_test_started_utc"])

    def test_manifest_rejects_missing_and_wrong_ready_artifacts(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            manifest = root / "manifest.json"
            base = {"schema": "lavos-hardware-acceptance-bundle-v1",
                    "profiles": [{"id": "HW-A", "readiness": "READY_FOR_RAM_BOOT",
                                  "artifact": "Image", "sha256": "0" * 64}]}
            manifest.write_text(json.dumps(base), encoding="utf-8")
            with mock.patch.object(lavtest, "ROOT", root):
                with self.assertRaisesRegex(ValueError, "missing"):
                    lavtest.load_and_verify_manifest(manifest, verify_hashes=True)
                (root / "Image").write_bytes(b"actual")
                with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                    lavtest.load_and_verify_manifest(manifest, verify_hashes=True)

    def test_bad_hash_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            f = root / "dummy.bin"
            f.write_bytes(b"hello")
            m = root / "manifest.json"
            m.write_text(json.dumps({
                "schema": "lavos-hardware-acceptance-bundle-v1",
                "profiles": [{"id": "T1", "artifact": "dummy.bin", "sha256": "0" * 64,
                              "readiness": "READY_FOR_RAM_BOOT"}],
            }), encoding="utf-8")
            with mock.patch.object(lavtest, "ROOT", root):
                with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                    lavtest.load_and_verify_manifest(m, verify_hashes=True)

    def test_manifest_hash_checks_unready_declared_artifact(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            artifact = root / "experimental-Image"
            artifact.write_bytes(b"emulator-only artifact")
            manifest = root / "manifest.json"
            row = {"id": "HW-SLOB", "artifact": artifact.name,
                   "sha256": hashlib.sha256(artifact.read_bytes()).hexdigest(),
                   "readiness": "EMULATOR_VALIDATED_HARDWARE_PENDING"}
            manifest.write_text(json.dumps({
                "schema": "lavos-hardware-acceptance-bundle-v1",
                "profiles": [row],
            }), encoding="utf-8")
            with mock.patch.object(lavtest, "ROOT", root):
                lavtest.load_and_verify_manifest(manifest, verify_hashes=True)
                row["sha256"] = "0" * 64
                manifest.write_text(json.dumps({
                    "schema": "lavos-hardware-acceptance-bundle-v1",
                    "profiles": [row],
                }), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                    lavtest.load_and_verify_manifest(manifest, verify_hashes=True)

    def test_manifest_verifies_auxiliary_artifacts_and_rejects_bad_paths(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            kernel = root / "Image"
            app = root / "application.bflt"
            nor = root / "virtual-nor.img"
            kernel.write_bytes(b"kernel")
            app.write_bytes(b"PIC application")
            nor.write_bytes(b"NOR fixture")
            profile = {
                "id": "HW-APP-XIP",
                "readiness": "EMU_VALIDATED_AWAITING_APPROVAL",
                "artifact": kernel.name,
                "sha256": hashlib.sha256(kernel.read_bytes()).hexdigest(),
                "auxiliary_artifacts": [
                    {"name": "application", "path": app.name,
                     "sha256": hashlib.sha256(app.read_bytes()).hexdigest()},
                    {"name": "virtual NOR", "path": nor.name,
                     "sha256": hashlib.sha256(nor.read_bytes()).hexdigest()},
                ],
            }
            manifest = root / "manifest.json"
            manifest.write_text(json.dumps({
                "schema": "lavos-hardware-acceptance-bundle-v1",
                "profiles": [profile],
            }), encoding="utf-8")
            with mock.patch.object(lavtest, "ROOT", root):
                lavtest.load_and_verify_manifest(manifest, verify_hashes=True)
                profile["auxiliary_artifacts"][0]["sha256"] = "0" * 64
                manifest.write_text(json.dumps({
                    "schema": "lavos-hardware-acceptance-bundle-v1",
                    "profiles": [profile],
                }), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "SHA-256 mismatch for HW-APP-XIP application"):
                    lavtest.load_and_verify_manifest(manifest, verify_hashes=True)
                profile["auxiliary_artifacts"][0]["path"] = "../application.bflt"
                manifest.write_text(json.dumps({
                    "schema": "lavos-hardware-acceptance-bundle-v1",
                    "profiles": [profile],
                }), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "must stay inside the repository"):
                    lavtest.load_and_verify_manifest(manifest, verify_hashes=False)

    def test_write_session_reports(self):
        with tempfile.TemporaryDirectory() as td:
            sdir = Path(td) / "sess1"
            res = [
                {"id": "HW-01", "requirement": "S1-01", "state": "PASS", "detail": "ok"},
                {"id": "HW-SD-RW", "requirement": "S3-13", "state": "HARDWARE_PENDING", "detail": "card"},
            ]
            rep = lavtest.write_session_reports(sdir, "sess1", "HW-A", res)
            self.assertEqual(rep["total"], 2)
            self.assertEqual(rep["counts"]["PASS"], 1)
            self.assertTrue((sdir / "report.json").exists())
            self.assertTrue((sdir / "report.md").exists())
            self.assertTrue((sdir / "measurements.csv").exists())
            self.assertTrue((sdir / "serial.log").exists())
            self.assertTrue((sdir / "events.jsonl").exists())

    def test_evidence_import_maps_results_without_changing_canonical_state(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            artifact = root / "Image"
            artifact.write_bytes(b"reviewed image")
            artifact_hash = hashlib.sha256(artifact.read_bytes()).hexdigest()
            (root / "manifest.json").write_text(json.dumps({
                "schema": "lavos-hardware-acceptance-bundle-v1",
                "profiles": [{"id": "HW-A", "artifact": "Image",
                              "sha256": artifact_hash,
                              "readiness": "READY_FOR_RAM_BOOT"}],
            }), encoding="utf-8")
            (root / "ledger.json").write_text(json.dumps({
                "items": [{"id": "S0-01", "state": "IN_PROGRESS"}],
            }), encoding="utf-8")
            (root / "optimization.json").write_text(json.dumps({"items": []}),
                                                       encoding="utf-8")
            (root / "docs").mkdir()
            (root / "docs/STAGE0_3_BACKLOG.json").write_text(
                (root / "ledger.json").read_text(), encoding="utf-8")
            (root / "docs/optimization").mkdir()
            (root / "docs/optimization/OPTIMIZATION_BACKLOG.json").write_text(
                (root / "optimization.json").read_text(), encoding="utf-8")
            (root / "report.json").write_text(json.dumps({
                "schema": "lavos-lavtest-report-v2", "session_id": "s-evidence",
                "profile_id": "HW-A", "artifact_identity": artifact_hash,
                "results": [{"id": "HW-01", "requirement": "S1-01",
                             "protocol": 2, "state": "PASS",
                             "validation": "actual_linux_guest",
                             "result": "guest booted", "measurements": "uptime=1"}],
            }), encoding="utf-8")
            (root / "mapping.json").write_text(json.dumps({
                "schema": "lavos-lavtest-requirement-map-v1",
                "tests": [{"test_id": "HW-01", "lavtest_requirement_id": "S1-01",
                           "canonical_requirement_ids": ["S0-01"],
                           "requirement_specific_conditions": ["guest booted"]}],
            }), encoding="utf-8")
            with mock.patch.object(lavtest, "ROOT", root):
                packet = lavtest.import_reviewed_evidence(
                    root / "report.json", root / "manifest.json",
                    root / "mapping.json", root / "out/import.json")
            self.assertEqual(packet["review_status"], "REVIEW_REQUIRED")
            self.assertFalse(packet["canonical_ledgers_modified"])
            self.assertEqual(packet["results"][0]["import_status"],
                             "CANDIDATE_FOR_REVIEW")
            self.assertEqual(packet["results"][0]["canonical_requirement_ids"][0]
                             ["current_ledger_state"], "IN_PROGRESS")
            self.assertFalse(packet["results"][0]["automatic_requirement_state_change"])

    def test_repo_bundle_manifest_verifies(self):
        # Artifact hashes are exercised against isolated fixtures above. The live
        # checkout may be rebuilding HW-A during the campaign, so this test
        # validates the repository manifest schema and profile catalogue only.
        data = lavtest.load_and_verify_manifest(lavtest.DEFAULT_MANIFEST, verify_hashes=False)
        self.assertGreaterEqual(len(data["profiles"]), 10)
        ids = {item["id"] for item in data["profiles"]}
        self.assertTrue({"HW-LCD-A", "HW-APP-XIP", "HW-SLOB"}.issubset(ids))


if __name__ == "__main__":
    unittest.main()
