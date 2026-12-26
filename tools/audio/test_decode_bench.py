import os
import unittest

import decode_bench


class DecodeBenchTests(unittest.TestCase):
    def test_reference_known_samples(self):
        expected = {
            0x00: -32124, 0x7F: 0, 0x80: 32124, 0xFF: 0,
            0xD5: 716, 0x55: -716, 0xFD: 16, 0x7D: -16,
        }
        for code, value in expected.items():
            with self.subTest(code=code):
                self.assertEqual(decode_bench.decode_reference(code), value)

    def test_host_and_armv5_guest_benchmarks(self):
        result = decode_bench.run_suite(
            iterations=100_000,
            instruction_limit=500_000,
            compiler=os.environ.get("CC", "gcc"),
            arm_compiler="arm-none-eabi-gcc",
            objcopy="arm-none-eabi-objcopy",
            nm="arm-none-eabi-nm",
        )
        self.assertEqual(result["selftest"], "selftest=ok vectors=8")
        self.assertEqual(result["host_values_checked"], 256)
        self.assertGreater(result["guest_instructions"], 0)
        self.assertEqual(result["guest_samples"], 8 * 256)
        self.assertGreater(result["guest_instructions_per_sample"], 0)


if __name__ == "__main__":
    unittest.main()
