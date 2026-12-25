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


if __name__ == "__main__":
    unittest.main()
