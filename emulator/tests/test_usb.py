import struct
import unittest

from lavemu.bus import Cirq, ScriptedUsbDevice


class ScriptedUsbDeviceTests(unittest.TestCase):
    def test_ep0_reset_cleanup_without_setup_does_not_validate_response(self):
        usb = ScriptedUsbDevice(host_enumerate=True)
        usb.ep0_count = 0
        usb.ep0_csr = 1

        usb.write(usb.base + 0x11, 1, 0x40)
        usb.on_irq_eoi()

        self.assertIsNone(usb.ep0_setup)
        self.assertEqual(usb.host_responses, [])

    def test_host_waits_one_configured_tick_after_bus_reset(self):
        usb = ScriptedUsbDevice(host_enumerate=True,
                                reset_recovery_instructions=10000)
        usb.instruction = 100
        usb.bus_irq_enable = 4
        usb.bus_status = 4

        self.assertEqual(usb.read(usb.base + 0x06, 1), 4)

        self.assertEqual(usb.host_action, "setup")
        self.assertEqual(usb.host_due, 10100)
        self.assertEqual(usb.events[-1]["action"],
                         "virtual USB reset recovery interval")

    def test_reset_recovery_interval_must_be_positive(self):
        with self.assertRaises(ValueError):
            ScriptedUsbDevice(host_enumerate=True,
                              reset_recovery_instructions=0)

    def test_ep1_ack_can_delay_completion_irq_as_explicit_race_stimulus(self):
        usb = ScriptedUsbDevice(host_serial_race=True)
        cirq = Cirq()
        usb.attach_cirq(cirq)
        usb.ep1_in_fifo.extend(b"non-repeating-EP1-payload")
        usb.ep1_in_csr = 1
        usb.host_action = "ep1_ack"
        usb.host_due = 10

        usb.advance_instruction(10)

        self.assertEqual(usb.host_ep1_in_packets, [b"non-repeating-EP1-payload"])
        self.assertEqual(usb.ep1_irq_due, 522)
        self.assertNotIn(25, cirq.pending)

        usb.advance_instruction(522)

        self.assertIsNone(usb.ep1_irq_due)
        self.assertIn(25, cirq.pending)
        self.assertTrue(any(event.get("action") ==
                            "delayed virtual EP1 completion IRQ"
                            for event in usb.events))

    def test_ep1_race_stimulus_accepts_explicit_delay(self):
        usb = ScriptedUsbDevice(host_serial_race=True, ep1_irq_delay=2048)
        cirq = Cirq()
        usb.attach_cirq(cirq)
        usb.host_action = "ep1_ack"
        usb.host_due = 10

        usb.advance_instruction(10)

        self.assertEqual(usb.ep1_irq_due, 2058)

    def test_ep1_race_stimulus_rejects_negative_delay(self):
        with self.assertRaises(ValueError):
            ScriptedUsbDevice(host_serial_race=True, ep1_irq_delay=-1)

    @staticmethod
    def key_event_line(code, value, event_type=1):
        event = struct.pack("<iiHHI", 0, 0, event_type, code, value)
        return b" ".join(("%02x" % byte).encode("ascii") for byte in event)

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

    def test_rtc_host_profile_uses_the_fixture_calendar_response(self):
        usb = ScriptedUsbDevice(host_rtc=True)
        self.assertTrue(usb.host_serial)
        self.assertTrue(usb.host_enumerate)
        self.assertEqual(usb.serial_commands, list(usb.RTC_COMMANDS))
        self.assertEqual(usb.serial_responses[1:],
                         [usb.RTC_RESPONSE, usb.RTC_RESPONSE])

    def test_rootfs_host_profile_requires_process_root_diagnostics(self):
        usb = ScriptedUsbDevice(host_rootfs=True)
        usb.host_ep1_out_payloads = list(usb.serial_commands)
        usb.host_ep1_in_packets = [
            b"LavOS shell ready. Type help.\r\n"
            b"lavos# rootfs\r\n" + usb.ROOTFS_RESPONSE + b"\r\nlavos# "]

        usb._check_serial_output()

        self.assertTrue(usb.serial_test_complete)
        self.assertEqual(usb.serial_verified_commands, 1)
        self.assertEqual(usb.serial_integrity_errors, [])

    def test_rootfs_app_profile_executes_busybox_echo_symlink(self):
        from lavemu.regression import guest_result_passes
        usb = ScriptedUsbDevice(host_rootfs_apps=True)
        usb.host_ep1_out_payloads = list(usb.serial_commands)
        usb.host_ep1_in_packets = [
            b"LavOS shell ready. Type help.\r\nlavos# rootfs\r\n" +
            usb.ROOTFS_RESPONSE + b"\r\nlavos# "
        ]
        usb._check_serial_output()
        self.assertFalse(usb.serial_test_complete)
        usb.host_ep1_in_packets.append(
            b"exec /bin/echo rootfs-applet-ok\r\nrootfs-applet-ok\r\n"
            b"exec exit=0\r\nlavos# ")
        usb._check_serial_output()
        self.assertFalse(usb.serial_test_complete)
        self.assertEqual(usb.serial_verified_commands, 2)
        usb.host_ep1_in_packets.append(
            b"meminfo\r\nMemTotal: 2400 kB\r\nMemFree: 1700 kB\r\n"
            b"MemAvailable: 1400 kB\r\nSlab: 400 kB\r\n"
            b"SUnreclaim: 300 kB\r\nKernelStack: 120 kB\r\nlavos# ")
        usb._check_serial_output()
        self.assertTrue(usb.serial_test_complete)
        self.assertEqual(usb.serial_verified_commands, 3)
        self.assertEqual(usb.serial_integrity_errors, [])
        result = {
            "start_kernel_checkpoint_reached": True,
            "error": None,
            "virtual_usb_enumeration_complete": True,
            "virtual_usb_host_rootfs_apps": True,
            "virtual_usb_serial_complete": True,
            "virtual_usb_serial_commands_verified": 3,
            "virtual_usb_serial_integrity_errors": [],
            "virtual_usb_serial_meminfo": [{
                "MemTotal": 2400, "MemFree": 1700, "MemAvailable": 1400,
                "Slab": 400, "SUnreclaim": 300, "KernelStack": 120,
            }],
            "virtual_usb_host_ep1_in_packets": [
                packet.hex() for packet in usb.host_ep1_in_packets],
        }
        self.assertTrue(guest_result_passes("rootfs-apps", result))

    def test_rootfs_guest_oracle_rejects_mountpoint_only_claim(self):
        from lavemu.regression import guest_result_passes
        usb = ScriptedUsbDevice(host_rootfs=True)
        common = {
            "start_kernel_checkpoint_reached": True,
            "error": None,
            "virtual_usb_enumeration_complete": True,
            "virtual_usb_serial_complete": True,
            "virtual_usb_serial_commands_verified": 1,
            "virtual_usb_serial_integrity_errors": [],
            "virtual_usb_host_rootfs": True,
        }
        common["virtual_usb_host_ep1_in_packets"] = [
            (b"root=/dev/mmcblk0p1 on /mnt type romfs (ro)\r\n").hex()]
        self.assertFalse(guest_result_passes("rootfs", common))
        common["virtual_usb_host_ep1_in_packets"] = [
            (usb.ROOTFS_RESPONSE + b"\r\n").hex()]
        self.assertTrue(guest_result_passes("rootfs", common))

    def test_recovery_host_profile_requires_ram_shell_and_rootfs_identity(self):
        from lavemu.regression import guest_result_passes
        usb = ScriptedUsbDevice(host_recovery=True)
        self.assertTrue(usb.host_serial)
        self.assertTrue(usb.host_enumerate)
        self.assertEqual(usb.serial_responses,
                         [usb.ROOTFS_RECOVERY_RESPONSE])
        common = {
            "start_kernel_checkpoint_reached": True,
            "error": None,
            "virtual_usb_enumeration_complete": True,
            "virtual_usb_serial_complete": True,
            "virtual_usb_serial_commands_verified": 1,
            "virtual_usb_serial_integrity_errors": [],
            "virtual_usb_host_recovery": True,
        }
        common["virtual_usb_host_ep1_in_packets"] = [
            (b"LavOS shell ready. Type help.\r\n" +
             b"root=/ source=unconfirmed f_type=0x858458f6\r\n").hex()]
        self.assertTrue(guest_result_passes("recovery", common))
        common["virtual_usb_host_ep1_in_packets"] = [
            (b"LavOS shell ready. Type help.\r\n" +
             b"root=/ source=/dev/mmcblk0p1 type=romfs ro=1 f_type=0x7275\r\n").hex()]
        self.assertFalse(guest_result_passes("recovery", common))

    def test_memory_profile_parses_actual_guest_diagnostics(self):
        usb = ScriptedUsbDevice(host_memory=True)
        usb.host_ep1_out_payloads = list(usb.serial_commands)
        meminfo = (b"MemTotal: 3016 kB\r\nMemFree: 1800 kB\r\n"
                   b"MemAvailable: 1700 kB\r\nSlab: 1016 kB\r\n"
                   b"SUnreclaim: 788 kB\r\nKernelStack: 104 kB\r\n")
        output = (b"LavOS Linux serial ready. Type help.\r\r\nlavos> "
                  b"help\r\n" + usb.EXPECTED_HELP + b"\r\r\nlavos> "
                  b"uptime\r\n12.40 9.31\r\nlavos> "
                  b"meminfo\r\n" + meminfo + b"lavos> "
                  b"uptime\r\n13.10 9.90\r\nlavos> ")
        usb.host_ep1_in_packets = [output]

        usb._check_serial_output()

        self.assertTrue(usb.serial_test_complete)
        self.assertEqual(usb.serial_verified_commands, 4)
        self.assertEqual(usb.serial_meminfo[0]["MemTotal"], 3016)
        self.assertEqual(usb.serial_uptime, [12.4, 13.1])
        self.assertEqual(usb.serial_integrity_errors, [])

    def test_memory_profile_rejects_guest_ram_overflow(self):
        usb = ScriptedUsbDevice(host_memory=True)
        usb.host_ep1_out_payloads = list(usb.serial_commands[:3])
        usb.host_ep1_in_packets = [
            b"LavOS Linux serial ready. Type help.\r\r\nlavos> "
            b"help\r\n" + usb.EXPECTED_HELP + b"\r\r\nlavos> "
            b"uptime\r\n12.4 9.3\r\nlavos> "
            b"meminfo\r\nMemTotal: 8192 kB\r\nMemFree: 1 kB\r\n"
            b"MemAvailable: 1 kB\r\nSlab: 1 kB\r\nSUnreclaim: 1 kB\r\n"
            b"KernelStack: 1 kB\r\nlavos> "]

        usb._check_serial_output()

        self.assertFalse(usb.serial_test_complete)
        self.assertEqual(usb.serial_integrity_errors[0]["command"], "meminfo")

    def test_keypad_serial_acceptance_checks_all_matrix_events(self):
        usb = ScriptedUsbDevice(host_serial=True, host_keypad=True)
        usb.host_ep1_out_payloads = list(usb.serial_commands)
        probe = b"A" * 64 + b"B" * 48
        output = (b"LavOS Linux serial ready. Type help.\r\r\nlavos> " +
                  b"help\r\n" + usb.EXPECTED_HELP + b"\r\r\nlavos> " +
                  (b"txprobe\r\n" + probe + b"lavos> ") * 3 +
                  b"keys\r\n" + usb.KEY_SCAN_PREFIX +
                  b", 10s idle ends scan:\r\n")
        for _word, _bit, code in usb.KEYPAD_SCRIPT:
            output += (self.key_event_line(code, 1) + b"\r\n" +
                       self.key_event_line(0, 0, event_type=0) + b"\r\n" +
                       self.key_event_line(code, 0) + b"\r\n" +
                       self.key_event_line(0, 0, event_type=0) + b"\r\n")
        usb.host_ep1_in_packets = [output + b"lavos> "]

        usb._check_serial_output()

        self.assertTrue(usb.serial_test_complete)
        self.assertEqual(usb.serial_verified_commands, len(usb.serial_commands))
        self.assertEqual(usb.serial_integrity_errors, [])

    def test_keypad_serial_acceptance_rejects_missing_key_release(self):
        usb = ScriptedUsbDevice(host_serial=True, host_keypad=True)
        usb.host_ep1_out_payloads = list(usb.serial_commands)
        output = (b"LavOS Linux serial ready. Type help.\r\r\nlavos> " +
                  b"help\r\n" + usb.EXPECTED_HELP + b"\r\r\nlavos> " +
                  (b"txprobe\r\n" + b"A" * 64 + b"B" * 48 + b"lavos> ") * 3 +
                  b"keys\r\n" + usb.KEY_SCAN_PREFIX + b":\r\n")
        for _word, _bit, code in usb.KEYPAD_SCRIPT:
            output += self.key_event_line(code, 1) + b"\r\n"
            output += self.key_event_line(0, 0, event_type=0) + b"\r\n"
            if code != usb.KEYPAD_SCRIPT[-1][2]:
                output += self.key_event_line(code, 0) + b"\r\n"
                output += self.key_event_line(0, 0, event_type=0) + b"\r\n"
        usb.host_ep1_in_packets = [output + b"lavos> "]

        usb._check_serial_output()

        self.assertFalse(usb.serial_test_complete)
        self.assertEqual(usb.serial_integrity_errors[0]["reason"],
                         "key matrix event sequence mismatch")

    def test_led_serial_acceptance_checks_both_control_responses(self):
        usb = ScriptedUsbDevice(host_led=True)
        usb.host_ep1_out_payloads = list(usb.serial_commands)
        output = (b"LavOS Linux serial ready. Type help.\r\r\nlavos> " +
                  b"help\r\n" + usb.EXPECTED_HELP + b"\r\r\nlavos> " +
                  b"ledon\r\nKeypad LED on requested.\r\nlavos> " +
                  b"ledoff\r\nKeypad LED off requested.\r\nlavos> ")
        usb.host_ep1_in_packets = [output]

        usb._check_serial_output()

        self.assertTrue(usb.serial_test_complete)
        self.assertEqual(usb.serial_verified_commands, 3)
        self.assertEqual(usb.serial_integrity_errors, [])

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

    def test_serial_accepts_split_packet_boundaries(self):
        usb = ScriptedUsbDevice(host_serial=True)
        usb.host_ep1_out_payloads = list(usb.serial_commands)
        probe = b"A" * 64 + b"B" * 48
        full = (b"LavOS Linux serial ready. Type help.\r\r\n"
                b"lavos> help\r\n" + usb.EXPECTED_HELP + b"\r\r\n"
                b"lavos> txprobe\r\n" + probe +
                b"lavos> txprobe\r\n" + probe +
                b"lavos> txprobe\r\n" + probe + b"lavos> ")
        # Split across odd non-64-byte boundaries (7, 19, 64, 13, 64, remainder).
        cuts = (0, 7, 26, 90, 103, 167, len(full))
        for start, end in zip(cuts, cuts[1:]):
            usb.host_ep1_in_packets.append(full[start:end])
            usb._check_serial_output()
        self.assertTrue(usb.serial_test_complete)
        self.assertEqual(usb.serial_verified_commands, 4)
        self.assertEqual(usb.serial_integrity_errors, [])

    def test_usb_pullup_schedules_reset_and_rejects_bad_width(self):
        from lavemu.bus import MmioFault
        usb = ScriptedUsbDevice(host_serial=True)
        usb.write(0xA0900240, 4, usb.DPPULLUP)
        self.assertEqual(usb.value, usb.DPPULLUP)
        self.assertEqual(usb.host_action, "bus_reset")
        self.assertIsNotNone(usb.host_due)
        with self.assertRaises(MmioFault):
            usb.write(0xA0900240, 2, usb.DPPULLUP)


if __name__ == "__main__":
    unittest.main()
