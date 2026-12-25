import unittest

from lavemu.bus import ScriptedUsbDevice


class ScriptedUsbDeviceTests(unittest.TestCase):
    def test_device_descriptor_response_checks_guest_identity(self):
        usb = ScriptedUsbDevice(host_enumerate=True)
        usb.ep0_setup = usb.SETUPS[0]
        usb.ep0_response.extend(bytes.fromhex(
            "12010002ff0000402505a6a4180301020001"))

        usb._validate_response()

        self.assertEqual(len(usb.host_responses), 1)
        self.assertTrue(usb.host_responses[0]["valid"])
        self.assertEqual(usb.host_responses[0]["check"],
                         "Linux gadget device descriptor identity")

    def test_device_descriptor_wrong_vid_pid_is_rejected(self):
        usb = ScriptedUsbDevice(host_enumerate=True)
        usb.ep0_setup = usb.SETUPS[0]
        usb.ep0_response.extend(bytes.fromhex(
            "12010002ff0000408d0e0300180301020001"))

        usb._validate_response()

        self.assertFalse(usb.host_responses[0]["valid"])

    def test_set_address_is_checked_after_status_in_completion(self):
        usb = ScriptedUsbDevice(host_enumerate=True)
        usb.ep0_setup = usb.SETUPS[1]
        usb.address = 1
        usb.ep0_final = True
        usb.await_irq_eoi = "ep0_ack"

        usb.on_irq_eoi()

        self.assertTrue(usb.host_responses[0]["valid"])
        self.assertEqual(usb.host_action, "setup")

    def test_ep1_in_packet_is_captured_once_after_host_ack(self):
        usb = ScriptedUsbDevice(host_serial=True)
        usb.write(usb.base + 0x0e, 1, 1)
        usb.write(usb.base + 0x12, 1, 0x20)
        payload = b"guest-output-01"
        for byte in payload:
            usb.write(usb.base + 0x24, 1, byte)
        usb.write(usb.base + 0x11, 1, 1)

        usb.advance_instruction(usb.host_due)

        self.assertEqual(usb.host_ep1_in_packets, [payload])
        self.assertEqual(usb.tx_irq & 2, 2)

    def test_ep1_out_command_is_injected_as_bounded_packet(self):
        usb = ScriptedUsbDevice(host_serial=True)
        usb.rx_enable = 2
        usb._schedule("ep1_out", 1)

        usb.advance_instruction(1)

        self.assertEqual(usb.host_ep1_out_payloads, [b"help\n"])
        usb.write(usb.base + 0x0e, 1, 1)
        usb.write(usb.base + 0x12, 1, 0)
        self.assertEqual(usb.read(usb.base + 0x16, 1), 5)
        self.assertEqual(bytes(usb.read(usb.base + 0x24, 1) for _ in range(5)),
                         b"help\n")
        self.assertEqual(usb.rx_irq & 2, 2)

    def test_serial_host_waits_for_split_guest_prompt(self):
        usb = ScriptedUsbDevice(host_serial=True)
        usb.enum_complete = True
        usb.rx_enable = 2
        usb.host_ep1_in_packets = [
            b"LavOS Linux serial ready. Type help.\r", b"\r\n", b"lavos> "]

        usb.instruction = 10
        usb._check_serial_output()

        self.assertEqual(usb.host_action, "ep1_out")
        self.assertEqual(usb.host_due, 2058)

    def test_serial_acceptance_normalizes_tty_newline_conversion(self):
        usb = ScriptedUsbDevice(host_serial=True)
        usb.host_ep1_out_payloads = list(usb.SERIAL_COMMANDS)
        probe = b"A" * 64 + b"B" * 48
        output = (b"LavOS Linux serial ready. Type help.\r\r\nlavos> " +
                  b"help\r\n" + usb.EXPECTED_HELP + b"\r\r\nlavos> " +
                  (b"txprobe\r\n" + probe + b"lavos> ") * 3)
        usb.host_ep1_in_packets = [
            output]
        usb.write(usb.base + 0x0e, 1, 1)
        usb.write(usb.base + 0x12, 1, 0x20)
        usb.write(usb.base + 0x24, 1, ord("l"))
        usb.write(usb.base + 0x11, 1, 1)

        usb.advance_instruction(usb.host_due)

        self.assertTrue(usb.serial_test_complete)

    def test_serial_rejects_duplicate_bytes_before_prompt(self):
        usb = ScriptedUsbDevice(host_serial=True)
        usb.host_ep1_out_payloads = [b"help\n", b"txprobe\n"]
        probe = b"A" * 64 + b"B" * 48
        usb.host_ep1_in_packets = [
            b"LavOS Linux serial ready. Type help.\r\r\n"
            b"lavos> help\r\n" + usb.EXPECTED_HELP + b"\r\r\n"
            b"lavos> txprobe\r\n" + probe + probe + b"lavos> "]

        usb._check_serial_output()

        self.assertEqual(usb.serial_verified_commands, 1)
        self.assertFalse(usb.serial_test_complete)
        self.assertEqual(usb.serial_integrity_errors[0]["reason"],
                         "unexpected bytes between response and prompt")


if __name__ == "__main__":
    unittest.main()
