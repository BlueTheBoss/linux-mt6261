import unittest

from lavemu.bus import GptClockGate, KeypadGpio, MmioFault, PmuKeypadLed
from lavemu.bus import VirtualLcdClock, VirtualLcdPanel


def start_ramwr(panel):
    panel.write(panel.base + 0x04, 2, 1)
    panel.write(panel.base + 0x80, 4, 0)
    panel.write(panel.base + 0x0c, 2, 0)
    panel.write(panel.base + 0x0c, 2, 0x8000)


class VirtualLcdPanelTests(unittest.TestCase):
    def test_lcd_fixture_is_opt_in_and_accepts_only_scoped_setup(self):
        gate = GptClockGate()
        with self.assertRaises(MmioFault):
            gate.write(0xa0010320, 4, 0x81)
        gate = GptClockGate(lcd_enabled=True)
        gate.write(0xa0010320, 4, 0x81)
        gate.write(0xa001011c, 4, 0x50)
        self.assertEqual(gate.iocfg_11c, 0x50)
        with self.assertRaises(MmioFault):
            gate.write(0xa0010320, 4, 0x80)

        gpio = KeypadGpio()
        with self.assertRaises(MmioFault):
            gpio.write(gpio.base + 0x314, 4, 0)
        gpio = KeypadGpio(lcd_enabled=True)
        with self.assertRaises(MmioFault):
            gpio.write(gpio.base + 0x314, 4, 1 << 11)
        gpio.write(gpio.base + 0x00, 4, 0xA7C00806)
        gpio.write(gpio.base + 0x10, 4, 0x0003EEC0)
        gpio.write(gpio.base + 0x200, 4, 0)
        gpio.write(gpio.base + 0x210, 4, 0)
        gpio.write(gpio.base + 0x300, 4, 0x04000800)
        gpio.write(gpio.base + 0x310, 4, 0x00000800)
        gpio.write(gpio.base + 0x100, 4, 0x0001F7E9)
        gpio.write(gpio.base + 0x110, 4, 0x00E0113F)
        gpio.write(gpio.base + 0x500, 4, 0x0001F400)
        gpio.write(gpio.base + 0x510, 4, 0x0020113F)
        gpio.write(gpio.base + 0xA00, 4, 0xBC3E0000)
        gpio.write(gpio.base + 0xA10, 4, 0x000FE6C0)
        for offset in (0xB00, 0xB10, 0xB20, 0xB30):
            gpio.write(gpio.base + offset, 4, 0)
        for offset, value in ((0xC00, 0), (0xC10, 0x11111100),
                              (0xC20, 0x11111111), (0xC30, 0x11111111),
                              (0xC40, 0x11111111), (0xC50, 0x11011111),
                              (0xC60, 0x00221111)):
            gpio.write(gpio.base + offset, 4, value)
        gpio.write(gpio.base + 0x810, 4, 3 << 8)
        gpio.write(gpio.base + 0xC50, 4, 0x11111111)
        with self.assertRaisesRegex(MmioFault, "stock GPIO table mismatch"):
            gpio.write(gpio.base + 0xa10, 4, 0)
        with self.assertRaisesRegex(MmioFault, "GPIO45 mode 2"):
            gpio.write(gpio.base + 0xc50, 4, 2 << 20)

        pmu = PmuKeypadLed(lcd_enabled=True)
        self.assertEqual(pmu.read(0xa0700c00, 2), 0)
        pmu.write(0xa0700c00, 2, 0x43)
        clock = VirtualLcdClock()
        self.assertEqual(clock.read(clock.register, 2), 0)
        clock.write(clock.register, 2, 0x10)
        self.assertEqual(clock.value, 0x10)

    def test_gpio47_strap_requires_direction_and_mux(self):
        for high in (False, True):
            gpio = KeypadGpio(lcd_enabled=True, strap_high=high)
            base = gpio.base
            gpio.write(base + 0x010, 4, 0x3eec0)
            gpio.write(base + 0xc50, 4, 0x11111111)
            with self.assertRaises(MmioFault):
                gpio.read(base + 0x410, 4)
            gpio.write(base + 0xc50, 4, 0x01111111)
            with self.assertRaises(MmioFault):
                gpio.read(base + 0x410, 4)
            gpio.write(base + 0x018, 4, 1 << 15)
            self.assertEqual(gpio.read(base + 0x410, 4), int(high) << 15)
            self.assertEqual(gpio.read(base + 0x010, 4), 0x36ec0)
            with self.assertRaises(MmioFault):
                gpio.read(base + 0x414, 4)
            with self.assertRaises(MmioFault):
                gpio.write(base + 0x318, 4, 1 << 15)
            gpio.write(base + 0x010, 4, 0x3eec0)
            gpio.write(base + 0xc50, 4, 0x11111111)
            with self.assertRaises(MmioFault):
                gpio.read(base + 0x410, 4)

    def test_panel_id_requires_command_dummy_then_two_byte_reads(self):
        panel = VirtualLcdPanel("st7735s")
        panel.write(panel.base + 0x1c, 4, 0x100)
        panel.write(panel.base + 0xf80, 1, 0x04)
        with self.assertRaises(MmioFault):
            panel.read(panel.base + 0xf90, 1)
        self.assertEqual(panel.read(panel.base + 0xf90, 2), 0)
        self.assertEqual(panel.read(panel.base + 0xf90, 1), 0x89)
        self.assertEqual(panel.read(panel.base + 0xf90, 1), 0xf0)
        with self.assertRaises(MmioFault):
            panel.read(panel.base + 0xf90, 1)

    def test_lcd_002_replays_both_id_reads(self):
        panel = VirtualLcdPanel("lcd-002")
        panel.write(panel.base + 0x1c, 4, 0x00102210)
        for _ in range(2):
            panel.write(panel.base + 0xf80, 1, 0x04)
            panel.read(panel.base + 0xf90, 2)
            self.assertEqual(panel.read(panel.base + 0xf90, 1), 0x13)
            self.assertEqual(panel.read(panel.base + 0xf90, 1), 0xc0)
        self.assertEqual(panel.id_bytes_read, 4)
        with self.assertRaises(ValueError):
            VirtualLcdPanel("13c0")

    def test_rgb565_window_writes_guest_pixels_in_order(self):
        panel = VirtualLcdPanel("gc9106")
        panel.write(panel.base + 0x1c, 4, 0x100)
        panel.write(panel.base + 0xf80, 1, 0x2a)
        for value in (0, 1, 0, 2):
            panel.write(panel.base + 0xf90, 1, value)
        panel.write(panel.base + 0xf80, 1, 0x2b)
        for value in (0, 3, 0, 3):
            panel.write(panel.base + 0xf90, 1, value)
        panel.write(panel.base + 0xf80, 1, 0x2c)
        start_ramwr(panel)
        for value in (0xf8, 0, 0x07, 0xe0):
            panel.write(panel.base + 0xf90, 1, value)
        panel.write(panel.base + 0xf80, 1, 0x29)
        self.assertTrue(panel.display_on)
        self.assertEqual(panel.pixel_count, 2)
        self.assertEqual(panel.framebuffer[2 * (3 * 128 + 1):
                                           2 * (3 * 128 + 3)],
                         bytes((0xf8, 0x00, 0x07, 0xe0)))

    def test_pixel_overrun_and_unmodelled_access_fail_closed(self):
        panel = VirtualLcdPanel()
        panel.write(panel.base + 0x1c, 4, 0x100)
        panel.write(panel.base + 0xf80, 1, 0x2a)
        for value in (0, 0, 0, 0):
            panel.write(panel.base + 0xf90, 1, value)
        panel.write(panel.base + 0xf80, 1, 0x2b)
        for value in (0, 0, 0, 0):
            panel.write(panel.base + 0xf90, 1, value)
        panel.write(panel.base + 0xf80, 1, 0x2c)
        start_ramwr(panel)
        panel.write(panel.base + 0xf90, 1, 0)
        panel.write(panel.base + 0xf90, 1, 0)
        panel.write(panel.base + 0xf90, 1, 0)
        with self.assertRaises(MmioFault):
            panel.write(panel.base + 0xf90, 1, 0)
        with self.assertRaises(MmioFault):
            panel.read(panel.base + 0xf80, 1)

    def test_malformed_window_and_partial_pixel_fail_closed(self):
        panel = VirtualLcdPanel()
        panel.write(panel.base + 0x1c, 4, 0x100)
        panel.write(panel.base + 0xf80, 1, 0x2a)
        for value in (0, 1, 0, 2):
            panel.write(panel.base + 0xf90, 1, value)
        with self.assertRaisesRegex(MmioFault, "extra LCD address-window"):
            panel.write(panel.base + 0xf90, 1, 0)

        panel = VirtualLcdPanel()
        panel.write(panel.base + 0x1c, 4, 0x100)
        panel.write(panel.base + 0xf80, 1, 0x2a)
        panel.write(panel.base + 0xf90, 1, 0)
        with self.assertRaisesRegex(MmioFault, "incomplete address window"):
            panel.write(panel.base + 0xf80, 1, 0x2b)

        panel = VirtualLcdPanel()
        panel.write(panel.base + 0x1c, 4, 0x100)
        panel.write(panel.base + 0xf80, 1, 0x2c)
        start_ramwr(panel)
        panel.write(panel.base + 0xf90, 1, 0xf8)
        with self.assertRaisesRegex(MmioFault, "partial RGB565 pixel"):
            panel.write(panel.base + 0xf80, 1, 0x29)

    def test_pixel_data_requires_stock_ramwr_start_sequence(self):
        panel = VirtualLcdPanel()
        panel.write(panel.base + 0x1c, 4, 0x100)
        panel.write(panel.base + 0xf80, 1, 0x2c)
        with self.assertRaisesRegex(MmioFault, "stock RAMWR start"):
            panel.write(panel.base + 0xf90, 1, 0)

        start_ramwr(panel)
        panel.write(panel.base + 0xf90, 1, 0xf8)
        panel.write(panel.base + 0xf90, 1, 0)
        self.assertEqual(panel.ramwr_start_count, 1)
        self.assertEqual(panel.pixel_count, 1)

    def test_ppm_export_uses_guest_rgb565_pixels_and_native_geometry(self):
        panel = VirtualLcdPanel()
        panel.framebuffer[0:8] = bytes((0xf8, 0x00, 0x07, 0xe0,
                                        0x00, 0x1f, 0xff, 0xff))
        ppm = panel.ppm_bytes()
        header = b"P6\n128 160\n255\n"
        self.assertTrue(ppm.startswith(header))
        self.assertEqual(len(ppm) - len(header), 128 * 160 * 3)
        self.assertEqual(ppm[len(header):len(header) + 12], bytes((
            255, 0, 0, 0, 255, 0, 0, 0, 255, 255, 255, 255)))

    def test_out_of_range_address_window_is_rejected_before_pixel_write(self):
        panel = VirtualLcdPanel()
        panel.write(panel.base + 0x1c, 4, 0x100)
        panel.write(panel.base + 0xf80, 1, 0x2a)
        with self.assertRaisesRegex(MmioFault, "address window is invalid"):
            for value in (0, 127, 0, 128):
                panel.write(panel.base + 0xf90, 1, value)


if __name__ == "__main__":
    unittest.main()
