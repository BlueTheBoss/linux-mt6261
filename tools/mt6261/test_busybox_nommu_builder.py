#!/usr/bin/env python3
"""Guard the resolved BusyBox NOMMU configuration that HWA depends on."""

from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[2]
BUILDER = ROOT / "tools/mt6261/toolchain/build_busybox_nommu.sh"


class BusyBoxNommuBuilderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = BUILDER.read_text(encoding="utf-8")
        match = re.search(
            r"cat > \"\$FRAG\" <<'EOF'\n(.*?)\nEOF\n",
            cls.source,
            re.DOTALL,
        )
        if not match:
            raise AssertionError("BusyBox allconfig fragment was not found")
        cls.fragment = set(match.group(1).splitlines())
        guard = re.search(
            r"for sym in (.*?) do\n    if ! grep -qx",
            cls.source,
            re.DOTALL,
        )
        if not guard:
            raise AssertionError("resolved Kconfig guard was not found")
        cls.checked = set(guard.group(1).replace("\\\n", " ").split())

    def test_top_level_busybox_registry_is_enabled(self):
        self.assertIn("CONFIG_BUSYBOX=y", self.fragment)
        self.assertIn("CONFIG_BUSYBOX", self.checked)

    def test_shell_and_hw03_applets_are_checked_after_oldconfig(self):
        required = {
            "CONFIG_STATIC", "CONFIG_NOMMU", "CONFIG_SH_IS_HUSH",
            "CONFIG_HUSH", "CONFIG_HUSH_INTERACTIVE", "CONFIG_ECHO",
            "CONFIG_CAT", "CONFIG_TRUE", "CONFIG_FALSE", "CONFIG_GREP",
            "CONFIG_ENV",
        }
        self.assertTrue(required <= self.checked, sorted(required - self.checked))
        self.assertIn('CONFIG_BUSYBOX_EXEC_PATH="/bin/busybox"', self.source)
        self.assertIn('grep -qx \'CONFIG_BUSYBOX_EXEC_PATH="/bin/busybox"\'', self.source)


if __name__ == "__main__":
    unittest.main()
