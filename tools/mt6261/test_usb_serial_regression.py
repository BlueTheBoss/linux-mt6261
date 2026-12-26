#!/usr/bin/env python3
"""Host-only orchestration test using a fake tty bridge."""

from pathlib import Path
import tempfile
import textwrap
import unittest

from usb_serial_regression import run


class SerialRegressionTests(unittest.TestCase):
    def test_repeated_probe_and_meminfo_capture(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            bridge = root / "fake_bridge.py"
            bridge.write_text(textwrap.dedent("""\
                #!/usr/bin/env python3
                import os, signal, sys, tty
                tty.setraw(0)
                def stop(_sig, _frame): raise SystemExit(0)
                signal.signal(signal.SIGINT, stop)
                greeting = b"LavOS Linux serial ready. Type help.\\r\\nlavos> "
                os.write(1, greeting)
                os.write(2, (f"USB IN #1: {len(greeting)} byte(s): " +
                             " ".join(f"{value:02x}" for value in greeting) + "\\n").encode())
                sequence = 1
                command = bytearray()
                while True:
                    byte = os.read(0, 1)
                    if not byte:
                        break
                    if byte != b"\\r":
                        command.extend(byte)
                        continue
                    if bytes(command) == b"txprobe":
                        payload = b"A" * 64 + b"B" * 48
                        response = b"txprobe\\r\\n" + payload + b"lavos> "
                        os.write(1, response)
                        for offset in range(0, len(response), 64):
                            part = response[offset:offset + 64]
                            sequence += 1
                            line = (f"USB IN #{sequence}: {len(part)} byte(s): " +
                                    " ".join(f"{value:02x}" for value in part) + "\\n")
                            os.write(2, line.encode())
                    elif bytes(command) == b"meminfo":
                        os.write(1, b"meminfo\\r\\nMemTotal: 3016 kB\\r\\nlavos> ")
                    command.clear()
            """), encoding="utf-8")
            bridge.chmod(0o755)
            output = root / "capture"
            self.assertEqual(run(bridge, output, count=2, timeout=2), 0)
            self.assertEqual((output / "terminal-output.bin").read_bytes().count(b"MemTotal:"), 1)
            self.assertIn('"exact_responses": 2',
                          (output / "integrity-audit.json").read_text(encoding="utf-8"))

    def test_reconnect_without_one_shot_greeting(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            bridge = root / "fake_reconnect_bridge.py"
            bridge.write_text(textwrap.dedent("""\
                #!/usr/bin/env python3
                import os, signal, sys, tty
                tty.setraw(0)
                def stop(_sig, _frame): raise SystemExit(0)
                signal.signal(signal.SIGINT, stop)
                sequence = 0
                def emit(data):
                    global sequence
                    os.write(1, data)
                    for offset in range(0, len(data), 64):
                        part = data[offset:offset + 64]
                        sequence += 1
                        line = (f"USB IN #{sequence}: {len(part)} byte(s): " +
                                " ".join(f"{value:02x}" for value in part) + "\\n")
                        os.write(2, line.encode())
                command = bytearray()
                while True:
                    byte = os.read(0, 1)
                    if not byte: break
                    if byte != b"\\r":
                        command.extend(byte)
                        continue
                    name = bytes(command)
                    if name == b"help": response = b"Commands: help\\r\\nlavos> "
                    elif name == b"txprobe": response = b"A" * 64 + b"B" * 48 + b"lavos> "
                    elif name == b"meminfo": response = b"MemTotal: 3016 kB\\r\\nlavos> "
                    else: response = b"lavos> "
                    emit(name + b"\\r\\n" + response)
                    command.clear()
            """), encoding="utf-8")
            bridge.chmod(0o755)
            output = root / "capture"
            self.assertEqual(run(bridge, output, count=2, timeout=2), 0)
            summary = (output / "summary.json").read_text(encoding="utf-8")
            self.assertIn('"startup_sync": "help command (host reconnect)"', summary)
            self.assertIn('"exact_responses": 2',
                          (output / "integrity-audit.json").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
