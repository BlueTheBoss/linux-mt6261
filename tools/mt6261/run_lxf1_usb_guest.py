#!/usr/bin/env python3
"""Gate B: Actual Linux guest LXF1 binary file transfer over USB gadget ttyGS0.

Runs lavxfer_tty inside the real Linux 3.18.140 NOMMU guest on LavEmu, feeds
chunked (<= 64 B) binary LXF1 frames containing embedded NUL bytes over EP1 OUT,
decodes binary ACK frames returned over EP1 IN, verifies clean return to LavSH
(exec exit=0), and independently checks /tmp/xfer.bin via guest /bin/md5sum.
"""

import argparse
import hashlib
import io
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "emulator"))
sys.path.insert(0, str(ROOT / "tools" / "mt6261"))

import lavos_xfer_protocol as xp  # noqa: E402
from lavemu.bus import ScriptedUsbDevice  # noqa: E402
import lavemu.cpu as lcpu  # noqa: E402
from lavemu.kernel_probe import direct_image_probe  # noqa: E402


def make_payload(size: int = 300) -> bytes:
    return bytes(0 if i % 29 == 0 else ((i * 37 + 13) & 0xFF) for i in range(size))


def chunk_bytes(data: bytes, max_pkt: int = 64) -> list[bytes]:
    return [data[i:i + max_pkt] for i in range(0, len(data), max_pkt)]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--image", type=Path,
        default=ROOT / "build/out/mt6261-stage0-3-minimal-recovery/arch/arm/boot/Image",
    )
    parser.add_argument(
        "--sd-image", type=Path,
        default=ROOT / "build/out/lavos-stage0-3-native-acceptance-v3/system-rootfs-sd.img",
    )
    parser.add_argument("--instructions", type=int, default=140_000_000)
    parser.add_argument("--result", type=Path,
                        default=ROOT / "build/out/gateb-lxf1-usb-guest.json")
    args = parser.parse_args()

    payload = make_payload(300)
    expected_md5 = hashlib.md5(payload).hexdigest()
    raw_frames = list(xp.iter_file_frames(io.BytesIO(payload), session=7, chunk_size=128))
    frame_queue = list(raw_frames)
    pending_pkts: list[bytes] = []
    decoder = xp.FrameStreamDecoder()
    acks_seen = []
    state = {"phase": "wait_prompt", "ready_at": None, "offset": 0,
             "exec_cmd": b"exec /bin/lavxfer_tty --dir /tmp --name xfer.bin\n",
             "md5_cmd": b"exec /bin/md5sum /tmp/xfer.bin\n",
             "mem_cmd": b"meminfo\n",
             "md5_ok": False, "exit_ok": False, "meminfo_raw": "",
             "raw_rx": bytearray()}

    class Lxf1UsbDevice(ScriptedUsbDevice):
        def _send_ep1(self, data: bytes, instruction: int):
            self.host_ep1_out_payloads.append(data)
            self.ep1_out_fifo.extend(data)
            self.ep1_count = len(data)
            self.ep1_out_csr |= 1
            self.rx_irq |= 2
            self._inject_irq()
            self.events.append({
                "action": "virtual host EP1 OUT",
                "bytes": len(data),
                "instruction": instruction,
            })

        def step(self, instruction):
            if state["phase"] == "wait_raw" and state["ready_at"] is not None:
                if instruction >= state["ready_at"] and (self.rx_enable & 2) and not self.ep1_out_fifo:
                    state["phase"] = "sending_lxf1"
                    first = frame_queue.pop(0)
                    pending_pkts.extend(chunk_bytes(first, 64))
                    self._send_ep1(pending_pkts.pop(0), instruction)
                    return
            if state["phase"] == "sending_lxf1" and pending_pkts and (self.rx_enable & 2) and not self.ep1_out_fifo and self.host_action is None:
                self._schedule("ep1_out_raw", 1000)
                return
            super().step(instruction)

        def write(self, address, size, value):
            # Track instruction when scheduling raw packets
            super().write(address, size, value)

        def _check_serial_output(self):
            received = b"".join(self.host_ep1_in_packets)
            if state["phase"] == "sending_lxf1":
                new_bytes = received[state["offset"]:]
                state["offset"] = len(received)
                if new_bytes:
                    state["raw_rx"].extend(new_bytes)
                    # Check if we finished all LXF1 frames and returned to lavsh
                    if not frame_queue and not pending_pkts and b"exec exit=0" in state["raw_rx"] and b"lavos# " in state["raw_rx"]:
                        state["exit_ok"] = True
                        state["phase"] = "wait_md5"
                        state["offset"] = len(received)
                        self._schedule("send_md5", 2048)
                        return
                    # Parse binary ACK frames
                    try:
                        for f in decoder.feed(new_bytes):
                            if f.kind == xp.ACK:
                                acks_seen.append((f.kind, f.session, f.sequence))
                                if frame_queue and not pending_pkts:
                                    nxt = frame_queue.pop(0)
                                    pending_pkts.extend(chunk_bytes(nxt, 64))
                                    self._schedule("ep1_out_raw", 1000)
                    except Exception:
                        pass
                return

            if state["phase"] == "wait_prompt":
                norm = received.replace(b"\r\r\n", b"\r\n")
                if b"LavOS shell ready. Type help." in norm and b"lavos# " in norm:
                    state["phase"] = "wait_echo"
                    self._schedule("send_exec", 2048)
                return

            if state["phase"] == "wait_echo":
                if b"lavxfer_tty" in received:
                    state["phase"] = "wait_raw"
                    state["offset"] = len(received)
                    # Wait ~4M guest instructions for vfork+execve+tcsetattr(raw)
                    state["ready_at"] = self.instruction + 4_000_000
                return

            if state["phase"] == "wait_md5":
                chunk = received[state["offset"]:]
                if expected_md5.encode("ascii") in chunk and b"lavos# " in chunk:
                    state["md5_ok"] = True
                    state["offset"] = len(received)
                    state["phase"] = "wait_mem"
                    self._schedule("send_mem", 2048)
                return

            if state["phase"] == "wait_mem":
                chunk = received[state["offset"]:]
                if b"MemTotal:" in chunk and b"lavos# " in chunk:
                    state["meminfo_raw"] = chunk.decode("ascii", "replace")
                    state["phase"] = "done"
                    self.serial_test_complete = True
                return

    orig_handle = Lxf1UsbDevice.tick if hasattr(Lxf1UsbDevice, "tick") else None

    # Patch ScriptedUsbDevice inside lavemu.cpu so direct_image_probe uses our subclass
    def _wrap_custom_actions(self, instruction):
        self.instruction = instruction
        if state["phase"] == "wait_raw" and state["ready_at"] is not None:
            if instruction >= state["ready_at"] and (self.rx_enable & 2) and not self.ep1_out_fifo:
                state["phase"] = "sending_lxf1"
                first = frame_queue.pop(0)
                pending_pkts.extend(chunk_bytes(first, 64))
                self._send_ep1(pending_pkts.pop(0), instruction)
                return
        if state["phase"] == "sending_lxf1" and pending_pkts and (self.rx_enable & 2) and not self.ep1_out_fifo and self.host_action is None:
            self._schedule("ep1_out_raw", 1000)
            return
        if self.host_action is not None and instruction >= self.host_due:
            act = self.host_action
            if act == "send_exec":
                self.host_action = None
                self._send_ep1(state["exec_cmd"], instruction)
                return
            if act == "ep1_out_raw":
                self.host_action = None
                if pending_pkts:
                    self._send_ep1(pending_pkts.pop(0), instruction)
                return
            if act == "send_md5":
                self.host_action = None
                self._send_ep1(state["md5_cmd"], instruction)
                return
            if act == "send_mem":
                self.host_action = None
                self._send_ep1(state["mem_cmd"], instruction)
                return
        return ScriptedUsbDevice.advance_instruction(self, instruction)

    Lxf1UsbDevice.advance_instruction = _wrap_custom_actions
    orig_usb_cls = lcpu.ScriptedUsbDevice
    lcpu.ScriptedUsbDevice = Lxf1UsbDevice
    started = time.monotonic()
    try:
        res = direct_image_probe(
            args.image,
            instruction_count=args.instructions,
            instructions_per_tick=10000,
            execution_profile="accelerated",
            allow_upll_word_access=True,
            lcd_panel="lcd-002",
            msdc_profile="verified-a3-r2",
            sd_image_path=args.sd_image,
            usb_host_rootfs=True,
        )
    finally:
        lcpu.ScriptedUsbDevice = orig_usb_cls

    elapsed = time.monotonic() - started
    passed = (
        res.get("error") is None
        and len(acks_seen) == len(raw_frames)
        and state["exit_ok"]
        and state["md5_ok"]
    )
    raw_all_in = b"".join(bytes.fromhex(p) for p in res.get("virtual_usb_host_ep1_in_packets", []))
    report = {
        "schema": "lavos-gateb-lxf1-usb-guest-v1",
        "image": str(args.image),
        "image_sha256": res.get("image_sha256"),
        "sd_image": str(args.sd_image),
        "payload_bytes": len(payload),
        "expected_md5": expected_md5,
        "frames_sent": len(raw_frames),
        "acks_received": len(acks_seen),
        "acks": acks_seen,
        "exit_ok": state["exit_ok"],
        "md5_ok": state["md5_ok"],
        "phase_reached": state["phase"],
        "instruction_count": res.get("instruction_count"),
        "elapsed_seconds_host": round(elapsed, 3),
        "guest_error": res.get("error"),
        "meminfo_raw": state["meminfo_raw"],
        "in_tail_ascii": raw_all_in[-512:].decode("ascii", "replace"),
        "passed": passed,
        "hardware_verified": False,
    }
    args.result.parent.mkdir(parents=True, exist_ok=True)
    args.result.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
