#!/usr/bin/env python3
"""Guard hardware acceptance kernel options required by native userspace."""

from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[2]


class ConfigContractTests(unittest.TestCase):
    def test_nommu_uclibc_configs_use_linux_318_compatible_time_abi(self):
        for path in (
            "configs/uclibc_mt6261_nommu_defconfig",
            "configs/uclibc_mt6261_nommu_pic_defconfig",
        ):
            config = (ROOT / path).read_text()
            self.assertIn("# UCLIBC_USE_TIME64 is not set", config)

    def test_hardware_acceptance_has_working_unix98_devpts(self):
        config = (ROOT / "configs/mt6261_hardware_acceptance_defconfig").read_text()
        self.assertIn("CONFIG_UNIX98_PTYS=y", config)
        self.assertIn("CONFIG_DEVPTS_MULTIPLE_INSTANCES=y", config)
        self.assertNotIn("# CONFIG_DEVPTS_MULTIPLE_INSTANCES is not set", config)

    def test_hardware_acceptance_keeps_framebuffer_without_printk_lcd_console(self):
        config = (ROOT / "configs/mt6261_hardware_acceptance_defconfig").read_text()
        patch = (ROOT / "patches/0051-video-mt6261-decouple-framebuffer-from-printk-console.patch").read_text()
        self.assertIn("# CONFIG_MT6261_LAVBOOT_CONSOLE is not set", config)
        self.assertIn("CONFIG_MT6261_LCD_FRAMEBUFFER=y", config)
        self.assertIn("depends on ARCH_MT6261 && FB", patch)
        self.assertIn("initialized without printk console", patch)

    def test_lcd_comparison_profiles_hold_only_pio_mode_constant(self):
        optimized = (ROOT / "configs/mt6261_hardware_acceptance_defconfig").read_text()
        original = (ROOT / "configs/mt6261_hardware_acceptance_lcd_a_defconfig").read_text()
        self.assertIn("CONFIG_MT6261_LCD_FRAMEBUFFER=y", optimized)
        self.assertIn("CONFIG_MT6261_LCD_BURST_PIO=y", optimized)
        self.assertIn("CONFIG_MT6261_LCD_FRAMEBUFFER=y", original)
        self.assertIn("# CONFIG_MT6261_LCD_BURST_PIO is not set", original)
        normalized_optimized = optimized.replace("CONFIG_MT6261_LCD_BURST_PIO=y\n", "")
        normalized_original = original.replace("# CONFIG_MT6261_LCD_BURST_PIO is not set\n", "")
        self.assertEqual(normalized_optimized, normalized_original)


if __name__ == "__main__":
    unittest.main()
