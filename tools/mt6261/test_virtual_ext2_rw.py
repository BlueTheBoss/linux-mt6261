#!/usr/bin/env python3
"""Stage 3 Part A GATE 5: virtual writable SD (CMD24) & ext2 image integrity test.

Exercises only disposable temporary files; never accesses physical media.
"""

from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "emulator"))
sys.path.insert(0, str(ROOT / "tools" / "mt6261"))

import build_fs_fixture  # noqa: E402
from lavemu.sdcard import SdProtocolError, VirtualSdCard  # noqa: E402
from lavemu.storage import VirtualSdImage  # noqa: E402


def _init_card_to_transfer(card: VirtualSdCard) -> None:
    card.execute(0, 0)
    card.execute(8, 0x000001aa)
    card.execute(55, 0)
    card.execute(41, 0x40300000)
    card.execute(55, 0)
    card.execute(41, 0x40300000)
    card.execute(2, 0)
    card.execute(3, 0)
    card.execute(7, card.rca << 16)


class VirtualWritableSdTest(unittest.TestCase):
    def test_cmd24_write_readback_persist_and_bounds(self):
        with tempfile.TemporaryDirectory() as tmp:
            img_path = Path(tmp) / "rw.img"
            build_fs_fixture.build_partitioned_sd("ext2", img_path, total_sectors=2048)

            # 1. Read-only mode must reject writes cleanly.
            ro_store = VirtualSdImage(img_path, readonly=True)
            ro_card = VirtualSdCard(image=ro_store, high_capacity=True)
            _init_card_to_transfer(ro_card)
            with self.assertRaises((ValueError, OSError, SdProtocolError)):
                ro_card.execute(24, 100, data=b"\xab" * 512)
            ro_store.close()

            # 2. Disposable RW mode supports CMD24 write, sync, close, reopen & exact readback.
            payload = bytes((i * 73 + 19) & 0xff for i in range(512))
            rw_store = VirtualSdImage(img_path, readonly=False)
            rw_card = VirtualSdCard(image=rw_store, high_capacity=True)
            _init_card_to_transfer(rw_card)
            resp = rw_card.execute(24, 100, data=payload)
            self.assertEqual(resp.kind, "R1")
            self.assertEqual(resp.value, 0)
            self.assertEqual(rw_card.execute(17, 100).value, payload)
            # Out-of-bounds write must fail closed.
            with self.assertRaises((ValueError, OSError, SdProtocolError)):
                rw_card.execute(24, 99999, data=payload)
            # Wrong block length must fail closed.
            with self.assertRaises((ValueError, OSError, SdProtocolError)):
                rw_card.execute(24, 100, data=b"\x00" * 128)
            rw_store.close()

            # 3. Persistence check after reopen.
            reopen_store = VirtualSdImage(img_path, readonly=True)
            reopen_card = VirtualSdCard(image=reopen_store, high_capacity=True)
            _init_card_to_transfer(reopen_card)
            self.assertEqual(reopen_card.execute(17, 100).value, payload)
            reopen_store.close()


if __name__ == "__main__":
    unittest.main()
