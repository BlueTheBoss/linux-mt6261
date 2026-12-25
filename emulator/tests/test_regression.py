import re
import unittest
from pathlib import Path

from lavemu.bus import ScriptedUsbDevice
from lavemu.regression import guest_result_passes, msdc_result_passes


class RegressionContractTests(unittest.TestCase):
    def test_msdc_diagnostic_patch_hunk_covers_initcall(self):
        repo = Path(__file__).resolve().parents[2]
        patch = (repo / "patches/0020-mmc-add-mt6261-msdc-r2-diagnostic.patch").read_text()
        match = re.search(r"^@@ -0,0 \+1,(\d+) @@$", patch, re.MULTILINE)
        self.assertIsNotNone(match)
        added_lines = patch[match.end():].splitlines()
        self.assertEqual(int(match.group(1)),
                         sum(line.startswith("+") for line in added_lines))
        self.assertTrue(patch.rstrip().endswith("+late_initcall(mt6261_msdc_r2_diag);"))

    def test_basic_requires_start_kernel_checkpoint(self):
        self.assertFalse(guest_result_passes("basic", {}))
        self.assertTrue(guest_result_passes(
            "basic", {"start_kernel_checkpoint_reached": True}))
        self.assertFalse(guest_result_passes(
            "basic", {"start_kernel_checkpoint_reached": True,
                      "error": "unmapped MMIO"}))

    def test_serial_requires_enumeration_and_clean_exact_transcript(self):
        base = {"start_kernel_checkpoint_reached": True,
                "virtual_usb_enumeration_complete": True,
                "virtual_usb_serial_complete": True,
                "virtual_usb_serial_integrity_errors": []}
        self.assertTrue(guest_result_passes("serial", base))
        self.assertFalse(guest_result_passes(
            "serial", dict(base, virtual_usb_serial_integrity_errors=[{"reason": "duplicate"}])))
        self.assertFalse(guest_result_passes(
            "serial", dict(base, virtual_usb_enumeration_complete=False)))

    def test_enumeration_profile_requires_a_completed_host_sequence(self):
        base = {"start_kernel_checkpoint_reached": True,
                "virtual_usb_enumeration_complete": True}
        self.assertTrue(guest_result_passes("enumerate", base))
        self.assertFalse(guest_result_passes(
            "enumerate", dict(base, virtual_usb_enumeration_complete=False)))

    def test_keypad_requires_complete_ordered_matrix_transitions(self):
        base = {"start_kernel_checkpoint_reached": True,
                "virtual_usb_enumeration_complete": True,
                "virtual_usb_serial_complete": True,
                "virtual_usb_serial_integrity_errors": [],
                "virtual_keypad_transitions": [
                    {"word": word, "bit": bit, "pressed": pressed}
                    for word, bit, _code in ScriptedUsbDevice.KEYPAD_SCRIPT
                    for pressed in (True, False)]}
        self.assertTrue(guest_result_passes("keypad", base))
        self.assertFalse(guest_result_passes(
            "keypad", dict(base, virtual_keypad_transitions=[
                {"word": 4, "bit": 3, "pressed": True}])))
        self.assertFalse(guest_result_passes(
            "keypad", dict(base, virtual_keypad_transitions=list(reversed(
                base["virtual_keypad_transitions"])))))

    def test_msdc_unknown_r2_profile_requires_exact_guest_boundary(self):
        base = {"start_kernel_checkpoint_reached": True,
                "trace_checkpoint_name": "USB pull-up enabled",
                "error": "MSDC0 R2 RESP0..3 ordering is unknown pc=0x000dd4c0",
                "virtual_msdc_commands": [{"opcode": opcode} for opcode in
                                           (0, 8, 55, 41, 55, 41, 2)]}
        self.assertTrue(msdc_result_passes("msdc-unknown-r2", base))
        self.assertFalse(msdc_result_passes(
            "msdc-unknown-r2", dict(base, virtual_msdc_commands=base["virtual_msdc_commands"][:-1])))
        self.assertFalse(msdc_result_passes(
            "msdc-unknown-r2", dict(base, error="unmapped MMIO")))

    def test_msdc_synthetic_profile_requires_completion_through_init_attempt(self):
        base = {"start_kernel_checkpoint_reached": True,
                "trace_checkpoint_name": "init execution attempt",
                "error": None,
                "virtual_msdc_commands": [{"opcode": opcode} for opcode in
                                           (0, 8, 55, 41, 55, 41, 2)]}
        self.assertTrue(msdc_result_passes("msdc-synthetic-r2", base))
        self.assertFalse(msdc_result_passes(
            "msdc-synthetic-r2", dict(base, trace_checkpoint_name="GPT tick")))


if __name__ == "__main__":
    unittest.main()
