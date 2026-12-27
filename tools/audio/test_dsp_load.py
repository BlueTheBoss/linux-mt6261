import os
import unittest
import tempfile
from pathlib import Path

from dsp_load import (
    LoadValidationError,
    required_segments,
    validate_load,
    validate_stock_inputs,
)

AUDIO_ROOT = Path(__file__).resolve().parents[2]
PRIVATE_DUMP = os.environ.get("MT6261_STOCK_DUMP")
MANIFEST = AUDIO_ROOT / "docs/audio/stock-inputs.txt"


class DspLoadTests(unittest.TestCase):
    @unittest.skipUnless(PRIVATE_DUMP, "optional private stock image")
    def test_complete_selector_rows_and_table_inputs_match_stock_dump(self):
        result = validate_stock_inputs(PRIVATE_DUMP, MANIFEST)
        self.assertEqual(result["selector_rows_validated"], 6)
        self.assertEqual(result["table_rows_validated"], 15)
        self.assertEqual(result["image_bytes"], 4 * 1024 * 1024)
        self.assertEqual(result["selector_ids"], [0, 5, 7, 24, 25, 6001])

    @unittest.skipUnless(PRIVATE_DUMP, "optional private stock image")
    def test_reject_mutated_metadata(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest = Path(directory) / "manifest"
            for original, changed in (("stock=0x8000", "stock=0x8100"),
                                      ("declared=3066", "declared=3064"),
                                      ("offset=0x7ac4c", "offset=0x7ac4e")):
                manifest.write_text(MANIFEST.read_text().replace(original, changed, 1))
                with self.assertRaises(ValueError):
                    validate_stock_inputs(PRIVATE_DUMP, manifest)

    def test_zero_and_24_require_distinct_common_bank4_segments(self):
        zero = required_segments(0)
        selector24 = required_segments(24)
        self.assertEqual(zero, selector24)
        self.assertEqual(len(zero), 2)
        self.assertNotEqual(zero[0][2], zero[1][2])
        self.assertEqual([key[1] for key in zero], [4, 4])
        validate_load(0, zero, 0)
        validate_load(24, selector24, 0)

    def test_selector30_is_the_common_pair_exception(self):
        segments = required_segments(30)
        self.assertEqual(len(segments), 1)
        self.assertEqual(segments[0][0:2], (30, 3))
        validate_load(30, segments, 0)

    def test_6001_requires_c06_and_c12_not_just_bank4(self):
        required = required_segments(6001)
        self.assertEqual([key[0:2] for key in required], [(255, 4), (24, 4), (6001, 4), (6001, 3)])
        legacy_1771_segments = required[:-1]  # common C03/C02 + C06; omitted C12/DM3
        with self.assertRaisesRegex(LoadValidationError, "C12"):
            validate_load(6001, legacy_1771_segments, 0)

    def test_nonzero_discarded_loader_error_fails_closed(self):
        with self.assertRaisesRegex(LoadValidationError, "integer zero"):
            validate_load(0, required_segments(0), -1)
        with self.assertRaises(LoadValidationError):
            validate_load(0, required_segments(0), None)

    def test_segment_order_and_duplicates_are_checked(self):
        required = required_segments(6001)
        with self.assertRaisesRegex(LoadValidationError, "order"):
            validate_load(6001, tuple(reversed(required)), 0)
        with self.assertRaisesRegex(LoadValidationError, "duplicate"):
            validate_load(6001, required + (required[-1],), 0)

    def test_plain_bank_numbers_are_not_segment_keys(self):
        with self.assertRaises(LoadValidationError):
            validate_load(0, (4, 4), 0)

    def test_unknown_and_wrongly_typed_selectors_fail_closed(self):
        with self.assertRaises(LoadValidationError):
            required_segments(12345)
        with self.assertRaises(LoadValidationError):
            required_segments(True)


if __name__ == "__main__":
    unittest.main()
