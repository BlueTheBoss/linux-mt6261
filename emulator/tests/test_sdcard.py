import unittest
import tempfile
from pathlib import Path

from lavemu.sdcard import CardState, SdProtocolError, VirtualSdCard
from lavemu.bus import GptClockGate, KeypadGpio, MmioFault, MsdcController, PmuKeypadLed
from lavemu.storage import StorageError, VirtualSdImage


class VirtualSdCardTests(unittest.TestCase):
    def initialize(self, card, high_capacity=True):
        self.assertIsNotNone(card.execute(0))
        self.assertEqual(card.execute(8, 0x1aa).value, 0x1aa)
        card.execute(55)
        first = card.execute(41, 0x40300000)
        self.assertEqual(first.kind, "R3")
        self.assertFalse(first.value & (1 << 31))
        card.execute(55)
        second = card.execute(41, 0x40300000)
        self.assertTrue(second.value & (1 << 31))
        self.assertEqual(bool(second.value & (1 << 30)), high_capacity)

    def test_sd_v2_identification_sequence_and_raw_cid(self):
        card = VirtualSdCard(ready_after=2)
        self.initialize(card)
        self.assertEqual(card.state, CardState.READY)
        cid = card.execute(2)
        self.assertEqual(cid.kind, "R2")
        self.assertEqual(len(cid.value), 16)
        self.assertEqual(card.state, CardState.IDENTIFICATION)
        rca = card.execute(3)
        self.assertEqual((rca.kind, rca.value), ("R6", 0x12340000))
        self.assertEqual(card.state, CardState.STANDBY)

    def test_absent_card_fixture_never_responds_or_advances_state(self):
        card = VirtualSdCard(present=False)
        self.assertIsNone(card.execute(0))
        self.assertIsNone(card.execute(8, 0x1aa))
        self.assertEqual(card.state, CardState.IDLE)
        self.assertTrue(all(event.get("card_present") is False
                            for event in card.events))

    def test_application_command_prefix_is_required(self):
        card = VirtualSdCard()
        with self.assertRaisesRegex(SdProtocolError, "requires CMD55"):
            card.execute(41, 0x40300000)

    def test_acmd41_argument_cannot_change_during_initialization(self):
        card = VirtualSdCard(ready_after=3)
        card.execute(0)
        card.execute(8, 0x1aa)
        card.execute(55)
        card.execute(41, 0x40300000)
        card.execute(55)
        with self.assertRaisesRegex(SdProtocolError, "argument changed"):
            card.execute(41, 0x40f00000)

    def test_cmd2_before_ready_fails_and_unknown_commands_fail_closed(self):
        card = VirtualSdCard()
        with self.assertRaisesRegex(SdProtocolError, "ready state"):
            card.execute(2)
        with self.assertRaisesRegex(SdProtocolError, "unsupported SD command"):
            card.execute(25, 0)

    def test_bad_cmd8_echo_and_never_ready_fault_profiles(self):
        card = VirtualSdCard(fault_profile="cmd8-bad-echo")
        card.execute(0)
        self.assertEqual(card.execute(8, 0x1aa).value, 0x1ab)

        stuck = VirtualSdCard(fault_profile="acmd41-stays-busy", ready_after=1)
        stuck.execute(0)
        stuck.execute(8, 0x1aa)
        stuck.execute(55)
        response = stuck.execute(41, 0x40300000)
        self.assertFalse(response.value & (1 << 31))
        self.assertEqual(stuck.state, CardState.IDLE)

    def test_high_capacity_card_requires_hcs_and_restarts_after_cmd0(self):
        card = VirtualSdCard(high_capacity=True, ready_after=1)
        card.execute(0)
        card.execute(8, 0x1aa)
        card.execute(55)
        without_hcs = card.execute(41, 0x00300000)
        self.assertFalse(without_hcs.value & (1 << 31))
        self.assertFalse(without_hcs.value & (1 << 30))
        self.assertEqual(card.state, CardState.IDLE)

        # A changed initialization request requires restarting the sequence.
        card.execute(0)
        card.execute(8, 0x1aa)
        card.execute(55)
        with_hcs = card.execute(41, 0x40300000)
        self.assertTrue(with_hcs.value & (1 << 31))
        self.assertTrue(with_hcs.value & (1 << 30))
        self.assertEqual(card.state, CardState.READY)

    def test_selected_card_reads_and_writes_one_sector_in_virtual_image(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test-sd.img"
            with VirtualSdImage.create(path, 8) as image:
                card = VirtualSdCard(image=image, ready_after=1)
                card.execute(0)
                card.execute(8, 0x1aa)
                card.execute(55)
                self.assertTrue(card.execute(41, 0x40300000).value & (1 << 31))
                card.execute(2)
                card.execute(3)
                card.execute(7, card.rca << 16)
                self.assertEqual(card.state, CardState.TRANSFER)
                self.assertEqual(card.execute(16, 512).value, 0x900)
                payload = bytes(range(256)) * 2
                self.assertEqual(card.execute(17, 5).value, bytes(512))
                self.assertEqual(card.execute(24, 5, payload).value, 0)
                self.assertEqual(card.execute(17, 5).value, payload)

    def test_cmd16_is_limited_to_selected_state_and_fixture_block_size(self):
        card = VirtualSdCard()
        self.initialize(card)
        with self.assertRaisesRegex(SdProtocolError, "selected transfer state"):
            card.execute(16, 512)
        card.execute(2)
        card.execute(3)
        card.execute(7, card.rca << 16)
        with self.assertRaisesRegex(SdProtocolError, "only models 512-byte"):
            card.execute(16, 1024)

    def test_selected_card_requires_image_and_rejects_bad_addressing(self):
        card = VirtualSdCard()
        self.initialize(card)
        card.execute(2)
        card.execute(3)
        card.execute(7, card.rca << 16)
        with self.assertRaisesRegex(SdProtocolError, "no disposable"):
            card.execute(17, 0)

        standard = VirtualSdCard(high_capacity=False)
        self.initialize(standard, high_capacity=False)
        standard.execute(2)
        standard.execute(3)
        standard.execute(7, standard.rca << 16)
        with self.assertRaisesRegex(SdProtocolError, "not sector aligned"):
            standard.execute(17, 1)


class VirtualSdImageTests(unittest.TestCase):
    def test_sparse_image_sector_read_write_and_bounds(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test-sd.img"
            with VirtualSdImage.create(path, 8) as image:
                self.assertEqual(image.sectors, 8)
                self.assertEqual(image.read_sector(7), bytes(512))
                payload = bytes(range(256)) * 2
                image.write_sector(3, payload)
                image.sync()
                self.assertEqual(image.read_sector(3), payload)
                with self.assertRaisesRegex(StorageError, "outside"):
                    image.read_sector(8)
                with self.assertRaisesRegex(ValueError, "exactly 512"):
                    image.write_sector(0, b"short")

    def test_readonly_and_injected_failures(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test-sd.img"
            with VirtualSdImage.create(path, 4) as image:
                image.write_sector(1, b"R" * 512)
            with VirtualSdImage(path, readonly=True) as image:
                self.assertEqual(image.read_sector(1), b"R" * 512)
                with self.assertRaisesRegex(StorageError, "read-only"):
                    image.write_sector(1, bytes(512))
            with VirtualSdImage(path, fail_reads={1}, fail_writes={2}) as image:
                with self.assertRaisesRegex(StorageError, "read failure"):
                    image.read_sector(1)
                with self.assertRaisesRegex(StorageError, "write failure"):
                    image.write_sector(2, bytes(512))

    def test_only_nonempty_regular_sector_files_are_accepted(self):
        with tempfile.TemporaryDirectory() as directory:
            empty = Path(directory) / "empty.img"
            empty.write_bytes(b"")
            with self.assertRaisesRegex(StorageError, "regular 512-byte-sector"):
                VirtualSdImage(empty)


class MsdcControllerFixtureTests(unittest.TestCase):
    def send(self, controller, argument, command):
        controller.write(controller.base + 0x28, 4, argument)
        controller.write(controller.base + 0x24, 4, command)
        return controller.read(controller.base + 0x40, 4)

    def initialized_to_cmd2(self, controller):
        controller.write(controller.base, 4, 3)
        controller.write(controller.base, 4, 1)
        self.assertEqual(self.send(controller, 0, 0), controller.READY)
        self.assertEqual(self.send(controller, 0x1aa, 0x88), controller.READY)
        self.assertEqual(controller.read(controller.base + 0x30, 4), 0x1aa)
        self.assertEqual(self.send(controller, 0, 0xb7), controller.READY)
        self.send(controller, 0x40300000, 0x1a9)
        controller.read(controller.base + 0x30, 4)
        controller.read(controller.base + 0x40, 4)
        self.assertEqual(self.send(controller, 0, 0x502), controller.READY)

    def test_msdc_command_flow_keeps_unknown_r2_word_order_closed(self):
        controller = MsdcController(VirtualSdCard(ready_after=1))
        self.initialized_to_cmd2(controller)
        with self.assertRaisesRegex(MmioFault, "R2 RESP0..3 ordering is unknown"):
            controller.read(controller.base + 0x30, 4)

    def test_explicit_synthetic_r2_order_is_fixture_only(self):
        card = VirtualSdCard(ready_after=1)
        controller = MsdcController(card, r2_register_order=(0, 1, 2, 3))
        self.initialized_to_cmd2(controller)
        for index in range(4):
            expected = int.from_bytes(card.cid[index * 4:index * 4 + 4], "big")
            self.assertEqual(controller.read(controller.base + 0x30 + 4 * index, 4),
                             expected)

    def test_msdc_rejects_wrong_width_and_command_before_enable(self):
        controller = MsdcController()
        with self.assertRaisesRegex(MmioFault, "before controller enable"):
            controller.write(controller.base + 0x24, 4, 0)
        with self.assertRaisesRegex(MmioFault, "declared 32-bit"):
            controller.read(controller.base + 0x24, 1)

    def test_absent_card_fixture_reports_command_timeouts(self):
        controller = MsdcController(VirtualSdCard(present=False))
        controller.write(controller.base, 4, 3)
        controller.write(controller.base, 4, 1)
        self.assertEqual(self.send(controller, 0, 0), controller.TIMEOUT)
        self.assertEqual(self.send(controller, 0x1aa, 0x88), controller.TIMEOUT)

    def test_documented_board_setup_register_subset(self):
        gate = GptClockGate()
        gate.write(0xa0010324, 4, 1 << 3)
        gate.write(0xa001010c, 4, 1)
        self.assertTrue(gate.msdc_enabled)
        self.assertEqual(gate.read(0xa001010c, 4), 1)

        gpio = KeypadGpio()
        gpio.write(0xa0020c30, 4, 1 << 28)
        gpio.write(0xa0020c40, 4, 0x11111)
        self.assertEqual(gpio.read(0xa0020c30, 4), 1 << 28)

        pmu = PmuKeypadLed()
        pmu.write(pmu.VMC_CON0, 2, 1)
        self.assertEqual(pmu.read(pmu.VMC_CON0, 2), 1)

    def test_verified_a3_r2_order_returns_resp3_to_resp0_msb_first(self):
        # Synthetic CID only (never a real card serial number).
        synthetic_cid = bytes.fromhex("03534453443030344780000012345678")
        card = VirtualSdCard(cid=synthetic_cid, high_capacity=True, ready_after=1)
        controller = MsdcController(
            card=card, r2_register_order=MsdcController.VERIFIED_A3_R2_ORDER)
        controller.write(controller.base + 0x00, 4, 1)
        controller.write(controller.base + 0x24, 4, 0)
        self.assertEqual(controller.read(controller.base + 0x40, 4), 1)
        controller.write(controller.base + 0x28, 4, 0x1aa)
        controller.write(controller.base + 0x24, 4, 8)
        self.assertEqual(controller.read(controller.base + 0x40, 4), 1)
        controller.write(controller.base + 0x28, 4, 0)
        controller.write(controller.base + 0x24, 4, 55)
        self.assertEqual(controller.read(controller.base + 0x40, 4), 1)
        controller.write(controller.base + 0x28, 4, 0x40300000)
        controller.write(controller.base + 0x24, 4, 41)
        self.assertEqual(controller.read(controller.base + 0x40, 4), 1)
        controller.write(controller.base + 0x28, 4, 0)
        controller.write(controller.base + 0x24, 4, 2)
        self.assertEqual(controller.read(controller.base + 0x40, 4), 1)
        # Verified SD-001C physical order: RESP3..RESP0, MSB first.
        words = [controller.read(controller.base + 0x30 + 4 * i, 4) for i in range(4)]
        reconstructed = b"".join(words[i].to_bytes(4, "big") for i in (3, 2, 1, 0))
        self.assertEqual(reconstructed, synthetic_cid)

    def test_condd_reset_asserted_models_physical_cmd0_busy_timeout(self):
        controller = MsdcController(condd_reset_asserted=True)
        controller.write(controller.base + 0x00, 4, 1)
        self.assertEqual(controller.read(controller.base + 0x2c, 4), 0x8003)
        controller.write(controller.base + 0x24, 4, 0)
        self.assertEqual(controller.read(controller.base + 0x40, 4), 0)

    def test_cmd9_cmd13_and_cmd17_fifo_pio_path(self):
        from lavemu.sdcard import sd_crc7_trailer
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sd1024.img"
            with VirtualSdImage.create(path, sectors=1024) as image:
                pattern = bytes((i * 17 + 3) & 0xff for i in range(512))
                image.write_sector(0, pattern)
                image.sync()
            with VirtualSdImage(path, readonly=True) as image:
                card = VirtualSdCard(image=image, high_capacity=True, ready_after=1)
                ctrl = MsdcController(
                    card=card, r2_register_order=MsdcController.VERIFIED_A3_R2_ORDER)
                ctrl.write(ctrl.base + 0x00, 4, 1)
                # CMD0 -> CMD8 -> CMD55 -> ACMD41 -> CMD2 -> CMD3
                for cmd, arg in ((0, 0), (8, 0x1aa), (55, 0), (41, 0x40300000), (2, 0), (3, 0)):
                    ctrl.write(ctrl.base + 0x28, 4, arg)
                    ctrl.write(ctrl.base + 0x24, 4, cmd)
                    self.assertEqual(ctrl.read(ctrl.base + 0x40, 4), 1)
                # CMD9 (SEND_CSD) in STANDBY with RCA << 16
                rca_arg = card.rca << 16
                ctrl.write(ctrl.base + 0x28, 4, rca_arg)
                ctrl.write(ctrl.base + 0x24, 4, 9)
                self.assertEqual(ctrl.read(ctrl.base + 0x40, 4), 1)
                words = [ctrl.read(ctrl.base + 0x30 + 4 * i, 4) for i in range(4)]
                csd = b"".join(words[i].to_bytes(4, "big") for i in (3, 2, 1, 0))
                self.assertEqual(csd[-1], sd_crc7_trailer(csd[:-1]))
                csd_val = int.from_bytes(csd, "big")
                self.assertEqual(csd_val >> 126, 1)
                self.assertEqual((((csd_val >> 48) & 0x3fffff) + 1) * 1024, 1024)
                # CMD7 (SELECT) -> CMD13 (SEND_STATUS) -> TRANSFER + READY_FOR_DATA
                ctrl.write(ctrl.base + 0x28, 4, rca_arg)
                ctrl.write(ctrl.base + 0x24, 4, 7)
                self.assertEqual(ctrl.read(ctrl.base + 0x40, 4), 1)
                ctrl.write(ctrl.base + 0x28, 4, rca_arg)
                ctrl.write(ctrl.base + 0x24, 4, 13)
                self.assertEqual(ctrl.read(ctrl.base + 0x40, 4), 1)
                r1 = ctrl.read(ctrl.base + 0x30, 4)
                self.assertEqual((r1 >> 9) & 0xf, 4)  # R1_STATE_TRAN
                self.assertTrue(r1 & (1 << 8))        # R1_READY_FOR_DATA
                # CMD17 single-block PIO read from FIFO
                ctrl.write(ctrl.base + 0x20, 4, 512)
                ctrl.write(ctrl.base + 0x28, 4, 0)
                ctrl.write(ctrl.base + 0x24, 4, 17)
                self.assertEqual(ctrl.read(ctrl.base + 0x40, 4), 1)
                self.assertEqual(ctrl.read(ctrl.base + 0x04, 4), 0)  # FIFO non-empty
                data = b"".join(
                    ctrl.read(ctrl.base + 0x10, 4).to_bytes(4, "little")
                    for _ in range(128))
                self.assertEqual(data, pattern)
                self.assertEqual(ctrl.read(ctrl.base + 0x04, 4), 2)  # FIFO empty
                self.assertEqual(ctrl.read(ctrl.base + 0x44, 4), 1)  # BLKDONE
                self.assertEqual(ctrl.read(ctrl.base + 0x44, 4), 0)  # read-clear

    def test_msdc_data_fault_injection_reports_timeout_and_crc(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sd1024.img"
            with VirtualSdImage.create(path, sectors=1024):
                pass
            for fault, expected_sta in (("timeout", 2), ("crc", 4)):
                with VirtualSdImage(path, readonly=True) as image:
                    card = VirtualSdCard(image=image, high_capacity=True, ready_after=1)
                    ctrl = MsdcController(
                        card=card,
                        r2_register_order=MsdcController.VERIFIED_A3_R2_ORDER,
                        data_fault=fault, data_fault_opcode=17)
                    ctrl.write(ctrl.base + 0x00, 4, 1)
                    for cmd, arg in ((0, 0), (8, 0x1aa), (55, 0), (41, 0x40300000),
                                     (2, 0), (3, 0), (7, card.rca << 16)):
                        ctrl.write(ctrl.base + 0x28, 4, arg)
                        ctrl.write(ctrl.base + 0x24, 4, cmd)
                        ctrl.read(ctrl.base + 0x40, 4)
                    ctrl.write(ctrl.base + 0x20, 4, 512)
                    ctrl.write(ctrl.base + 0x28, 4, 0)
                    ctrl.write(ctrl.base + 0x24, 4, 17)
                    self.assertEqual(ctrl.read(ctrl.base + 0x40, 4), 1)
                    self.assertEqual(ctrl.read(ctrl.base + 0x04, 4), 2)
                    self.assertEqual(ctrl.read(ctrl.base + 0x44, 4), expected_sta)

    def test_opcode_scoped_fault_leaves_sd_initialization_data_available(self):
        card = VirtualSdCard(ready_after=1)
        ctrl = MsdcController(
            card=card,
            r2_register_order=MsdcController.VERIFIED_A3_R2_ORDER,
            data_fault="timeout", data_fault_opcode=17)
        ctrl.write(ctrl.base + 0x00, 4, 1)
        for cmd, arg in ((0, 0), (8, 0x1aa), (55, 0), (41, 0x40300000),
                         (2, 0), (3, 0), (7, card.rca << 16), (55, 0)):
            ctrl.write(ctrl.base + 0x28, 4, arg)
            ctrl.write(ctrl.base + 0x24, 4, cmd)
            ctrl.read(ctrl.base + 0x40, 4)
        ctrl.write(ctrl.base + 0x20, 4, 8)
        ctrl.write(ctrl.base + 0x28, 4, 0)
        ctrl.write(ctrl.base + 0x24, 4, 51)
        self.assertEqual(ctrl.read(ctrl.base + 0x40, 4), 1)
        self.assertEqual(ctrl.read(ctrl.base + 0x44, 4), 1)
        for _ in range(2):
            ctrl.read(ctrl.base + 0x10, 4)
        self.assertEqual(ctrl.read(ctrl.base + 0x04, 4), 2)
        self.assertEqual(ctrl.read(ctrl.base + 0x44, 4), 0)

    def test_cmd24_opt_in_write_and_fault_rejection(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sd1024-rw.img"
            with VirtualSdImage.create(path, sectors=1024):
                pass
            with VirtualSdImage(path, readonly=False) as image:
                card = VirtualSdCard(image=image, high_capacity=True, ready_after=1)
                ro_ctrl = MsdcController(
                    card=card, r2_register_order=MsdcController.VERIFIED_A3_R2_ORDER)
                ro_ctrl.write(ro_ctrl.base + 0x00, 4, 1)
                with self.assertRaises(MmioFault):
                    ro_ctrl.write(ro_ctrl.base + 0x24, 4, 0x2898)

                rw_ctrl = MsdcController(
                    card=card,
                    r2_register_order=MsdcController.VERIFIED_A3_R2_ORDER,
                    allow_cmd24_write=True)
                rw_ctrl.write(rw_ctrl.base + 0x00, 4, 1)
                for cmd, arg in ((0, 0), (8, 0x1aa), (55, 0), (41, 0x40300000),
                                 (2, 0), (3, 0), (7, card.rca << 16)):
                    rw_ctrl.write(rw_ctrl.base + 0x28, 4, arg)
                    rw_ctrl.write(rw_ctrl.base + 0x24, 4, cmd)
                    self.assertEqual(rw_ctrl.read(rw_ctrl.base + 0x40, 4), 1)
                pattern = bytes((i * 73 + 19) & 0xff for i in range(512))
                rw_ctrl.write(rw_ctrl.base + 0x20, 4, 512)
                rw_ctrl.write(rw_ctrl.base + 0x28, 4, 10)
                rw_ctrl.write(rw_ctrl.base + 0x24, 4, 0x2898)
                self.assertEqual(rw_ctrl.read(rw_ctrl.base + 0x40, 4), 1)
                for i in range(0, 512, 4):
                    rw_ctrl.write(rw_ctrl.base + 0x10, 4,
                                  int.from_bytes(pattern[i:i + 4], "little"))
                self.assertEqual(rw_ctrl.read(rw_ctrl.base + 0x44, 4), 1)
                rw_ctrl.write(rw_ctrl.base + 0x28, 4, 10)
                rw_ctrl.write(rw_ctrl.base + 0x24, 4, 0x0891)
                self.assertEqual(rw_ctrl.read(rw_ctrl.base + 0x40, 4), 1)
                readback = b"".join(
                    rw_ctrl.read(rw_ctrl.base + 0x10, 4).to_bytes(4, "little")
                    for _ in range(128))
                self.assertEqual(readback, pattern)
                self.assertEqual(rw_ctrl.read(rw_ctrl.base + 0x44, 4), 1)

                crc_ctrl = MsdcController(
                    card=card,
                    r2_register_order=MsdcController.VERIFIED_A3_R2_ORDER,
                    allow_cmd24_write=True,
                    data_fault="crc")
                crc_ctrl.write(crc_ctrl.base + 0x00, 4, 1)
                crc_ctrl.write(crc_ctrl.base + 0x28, 4, 10)
                crc_ctrl.write(crc_ctrl.base + 0x24, 4, 0x2898)
                for _ in range(128):
                    crc_ctrl.write(crc_ctrl.base + 0x10, 4, 0xDEADBEEF)
                self.assertEqual(crc_ctrl.read(crc_ctrl.base + 0x44, 4), 4)
            self.assertEqual(path.read_bytes()[10 * 512:11 * 512], pattern)


if __name__ == "__main__":
    unittest.main()
