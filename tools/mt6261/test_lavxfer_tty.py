#!/usr/bin/env python3
"""Host end-to-end tests for raw-TTY LXF1 receiver (lavxfer_tty.c)."""

import io
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "mt6261"))
import lavos_xfer_protocol as xp  # noqa: E402


class LavXferTtyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tempdir = tempfile.TemporaryDirectory()
        cls.binary = Path(cls.tempdir.name) / "lavxfer_tty"
        subprocess.run(
            [
                "cc", "-O2", "-Wall", "-Wextra", "-Werror",
                "-o", str(cls.binary),
                str(ROOT / "tools/mt6261/userspace/lavxfer_tty.c"),
                str(ROOT / "userspace/lavxfer/lavxfer.c"),
                str(ROOT / "userspace/lavxfer/file_txn.c"),
                str(ROOT / "userspace/lavxfer/posix_writer.c"),
                str(ROOT / "userspace/lavxfer/transfer.c"),
            ],
            check=True,
        )

    @classmethod
    def tearDownClass(cls):
        cls.tempdir.cleanup()

    def _run_transfer(self, dest_dir: Path, name: str, payload: bytes,
                      session: int, chunk_size: int = 128,
                      corrupt_commit_crc: bool = False):
        proc = subprocess.Popen(
            [str(self.binary), "--dir", str(dest_dir), "--name", name],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        )
        frames = list(xp.iter_file_frames(
            io.BytesIO(payload), session=session, chunk_size=chunk_size))
        if corrupt_commit_crc:
            last = xp.decode(frames[-1])
            length, crc = xp.decode_file_metadata(last.payload)
            frames[-1] = xp.encode(xp.Frame(
                last.kind, last.session, last.sequence,
                xp.encode_file_metadata(length, crc ^ 0xFFFFFFFF)))
        responses = []
        for raw in frames:
            proc.stdin.write(raw)
            proc.stdin.flush()
            hdr = proc.stdout.read(xp.HEADER.size)
            self.assertEqual(len(hdr), xp.HEADER.size)
            plen = int.from_bytes(hdr[16:18], "big")
            rest = proc.stdout.read(plen + xp.TRAILER.size)
            self.assertEqual(len(rest), plen + xp.TRAILER.size)
            responses.append(xp.decode(hdr + rest))
        proc.stdin.close()
        proc.stdout.close()
        rc = proc.wait(timeout=5)
        return rc, responses

    def test_empty_file_transfer(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            rc, resps = self._run_transfer(d, "empty.bin", b"", session=1)
            self.assertEqual(rc, 0)
            self.assertEqual((d / "empty.bin").read_bytes(), b"")
            self.assertTrue(all(r.kind == xp.ACK for r in resps))
            self.assertEqual(len(resps), 2)

    def test_multichunk_binary_with_nuls(self):
        payload = bytes(0 if i % 29 == 0 else (i * 37 + 13) & 0xFF
                        for i in range(600))
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            rc, resps = self._run_transfer(d, "data.bin", payload, session=2)
            self.assertEqual(rc, 0)
            self.assertEqual((d / "data.bin").read_bytes(), payload)
            self.assertTrue(all(r.kind == xp.ACK for r in resps))
            self.assertEqual(len(resps), 7)

    def test_bad_commit_crc_rejected_and_cleaned(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            rc, resps = self._run_transfer(
                d, "bad.bin", b"hello world", session=3,
                corrupt_commit_crc=True)
            self.assertNotEqual(rc, 0)
            self.assertEqual(resps[-1].kind, xp.ERROR)
            self.assertEqual(xp.decode_error(resps[-1]), (xp.COMMIT, 5))
            self.assertFalse((d / "bad.bin").exists())

    def test_unsafe_basename_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            for bad in ("../evil", "a/b", "", ".", ".."):
                r = subprocess.run([str(self.binary), "--dir", td, "--name", bad])
                self.assertEqual(r.returncode, 2)


if __name__ == "__main__":
    unittest.main()
