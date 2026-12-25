import unittest

from lavemu.bus import KeypadGpio, KeypadMatrix, MmioFault, PmuKeypadLed


class KeypadModelTests(unittest.TestCase):
    def test_led_model_requires_explicit_virtual_reset_for_initial_read(self):
        address = PmuKeypadLed.register
        led = PmuKeypadLed(virtual_reset_value=0)
        self.assertEqual(led.read(address, 2), 0)
        led.write(address, 2, 3)
        led.write(address, 2, 0)
        self.assertEqual([event["value"] for event in led.events
                          if event.get("operation") == "write"], [3, 0])
        with self.assertRaises(ValueError):
            PmuKeypadLed(virtual_reset_value=1)
        with self.assertRaises(MmioFault):
            PmuKeypadLed().read(address, 2)

    def test_matrix_is_active_low_and_timed_script_is_deterministic(self):
        keypad = KeypadMatrix()
        address = keypad.base + 4 + 4 * 4  # word 4
        self.assertEqual(keypad.read(address, 2), 0xffff)
        keypad.schedule_key(4, 3, True, 10)
        keypad.schedule_key(4, 3, False, 20)
        keypad.advance_instruction(9)
        self.assertEqual(keypad.read(address, 2), 0xffff)
        keypad.advance_instruction(10)
        self.assertEqual(keypad.read(address, 2), 0xfff7)
        keypad.advance_instruction(20)
        self.assertEqual(keypad.read(address, 2), 0xffff)
        transitions = [item["pressed"] for item in keypad.events
                       if item["action"] == "virtual key transition"]
        self.assertEqual(transitions,
                         [True, False])

    def test_matrix_rejects_undocumented_access(self):
        keypad = KeypadMatrix()
        with self.assertRaises(MmioFault):
            keypad.read(keypad.base + 0x18, 2)
        with self.assertRaises(MmioFault):
            keypad.read(keypad.base + 4, 4)

    def test_gpio_model_is_limited_to_driver_pinmux_registers(self):
        gpio = KeypadGpio()
        address = gpio.base + 0x0100
        self.assertEqual(gpio.read(address, 4), 0)
        gpio.write(address, 4, 0x0001f000)
        self.assertEqual(gpio.read(address, 4), 0x0001f000)
        with self.assertRaises(MmioFault):
            gpio.read(gpio.base + 0x0104, 4)


if __name__ == "__main__":
    unittest.main()
