"""Optional PySide6 interactive PC frontend for LavEmu.

Headless ``lavemu`` remains completely Qt-free; only this module imports
``PySide6``. Styled in Modern Monochrome Brutalism (sharp corners, high
contrast monochrome surfaces, monospace telemetry).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import struct
import threading
import time

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QFont, QImage, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .bus import PmuKeypadLed, VirtualLcdPanel
from .cpu import ArmCpu, CpuFault
from .kernel_probe import ATAGS_BASE, IMAGE_BASE, MACHINE_ID, RAM_END
from .memory import AddressSpace


# Verified 20-key Lava A3 matrix coordinates matching ScriptedUsbDevice.KEYPAD_SCRIPT.
VIRTUAL_KEYS = (
    ("F1", 3, 7, 59), ("UP", 4, 3, 103), ("F2", 2, 14, 60),
    ("LEFT", 2, 5, 105), ("OK", 1, 6, 352), ("RIGHT", 3, 4, 106),
    ("CALL", 3, 1, 231), ("DOWN", 0, 7, 108), ("BACK", 4, 6, 11),
    ("1", 1, 3, 2), ("2", 1, 9, 3), ("3", 1, 0, 4),
    ("4", 0, 4, 5), ("5", 0, 10, 6), ("6", 0, 1, 7),
    ("7", 2, 2, 8), ("8", 2, 8, 9), ("9", 1, 15, 10),
    ("*", 4, 0, 55), ("0", 3, 13, 523),
)

HOST_KEY_MAP = {
    Qt.Key.Key_F1: (3, 7),
    Qt.Key.Key_F2: (2, 14),
    Qt.Key.Key_Up: (4, 3),
    Qt.Key.Key_Down: (0, 7),
    Qt.Key.Key_Left: (2, 5),
    Qt.Key.Key_Right: (3, 4),
    Qt.Key.Key_Return: (1, 6),
    Qt.Key.Key_Enter: (1, 6),
    Qt.Key.Key_Escape: (4, 6),
    Qt.Key.Key_Backspace: (4, 6),
    Qt.Key.Key_1: (1, 3),
    Qt.Key.Key_2: (1, 9),
    Qt.Key.Key_3: (1, 0),
    Qt.Key.Key_4: (0, 4),
    Qt.Key.Key_5: (0, 10),
    Qt.Key.Key_6: (0, 1),
    Qt.Key.Key_7: (2, 2),
    Qt.Key.Key_8: (2, 8),
    Qt.Key.Key_9: (1, 15),
    Qt.Key.Key_Asterisk: (4, 0),
    Qt.Key.Key_0: (3, 13),
}

BRUTALIST_QSS = """
QWidget {
    background-color: #0d0d0d;
    color: #f0f0f0;
    font-family: monospace;
    font-size: 12px;
    border-radius: 0px;
}
QPushButton {
    background-color: #1a1a1a;
    color: #f0f0f0;
    border: 1px solid #555555;
    padding: 5px 8px;
}
QPushButton:hover {
    background-color: #2e2e2e;
    border-color: #ffffff;
}
QPushButton:pressed {
    background-color: #f0f0f0;
    color: #0d0d0d;
}
QPushButton:disabled {
    color: #666666;
    border-color: #333333;
}
QLineEdit, QPlainTextEdit, QComboBox {
    background-color: #000000;
    color: #f0f0f0;
    border: 1px solid #555555;
    padding: 4px;
}
QLabel#panelTitle {
    color: #ffffff;
    font-weight: bold;
    border-bottom: 1px solid #555555;
    padding-bottom: 2px;
}
QLabel#screenFrame {
    background-color: #000000;
    border: 2px solid #ffffff;
}
"""


def rgb565_be_to_qimage(framebuffer: bytes | bytearray,
                        width: int = VirtualLcdPanel.WIDTH,
                        height: int = VirtualLcdPanel.HEIGHT) -> QImage:
    """Convert big-endian RGB565 guest pixels into a detached RGB888 QImage."""
    expected = width * height * 2
    if len(framebuffer) != expected:
        raise ValueError("framebuffer must be %d bytes" % expected)
    rgb888 = bytearray(width * height * 3)
    for src in range(0, expected, 2):
        pixel = (framebuffer[src] << 8) | framebuffer[src + 1]
        r5 = (pixel >> 11) & 0x1f
        g6 = (pixel >> 5) & 0x3f
        b5 = pixel & 0x1f
        dst = (src // 2) * 3
        rgb888[dst] = (r5 << 3) | (r5 >> 2)
        rgb888[dst + 1] = (g6 << 2) | (g6 >> 4)
        rgb888[dst + 2] = (b5 << 3) | (b5 >> 2)
    return QImage(bytes(rgb888), width, height, width * 3,
                  QImage.Format.Format_RGB888).copy()


@dataclass
class SessionConfig:
    image_path: str = ""
    lcd_panel: str = "lcd-002"
    execution_profile: str = "accelerated"
    instructions_per_tick: int = 10000
    step_quantum: int = 100000
    sd_image_path: str = ""
    nor_image_path: str = ""
    nor_overlay_path: str = ""
    nor_erase_size: int | None = None
    nor_page_size: int | None = None


class LavEmuWindow(QMainWindow):
    """Interactive monochrome development frontend for LavEmu."""

    DISPLAY_SCALE = 2
    fault_signal = Signal(str)

    def __init__(self, initial_image: str | None = None):
        super().__init__()
        self.setWindowTitle("LavEmu — MT6261 Interactive Emulator")
        self.setStyleSheet(BRUTALIST_QSS)
        self.cpu: ArmCpu | None = None
        self.lcd: VirtualLcdPanel | None = None
        self.led: PmuKeypadLed | None = None
        self._cpu_lock = threading.Lock()
        self._stop_event = threading.Event()
        self._worker: threading.Thread | None = None
        self._seen_rx_packets = 0
        self._last_lcd_state: tuple[bool, int, int] | None = None
        self.running = False
        self.started_at = 0.0
        self.current_pc = IMAGE_BASE
        self.last_error = ""
        self.config = SessionConfig(image_path=initial_image or "")
        self.fault_signal.connect(self._on_worker_fault)

        self.timer = QTimer(self)
        self.timer.setInterval(100)
        self.timer.timeout.connect(self._refresh_ui)
        self._step_timer = QTimer(self)
        self._step_timer.setInterval(0)
        self._step_timer.timeout.connect(self._step_guest)

        self._build_ui()
        if initial_image:
            self.image_input.setText(initial_image)
        self._refresh_screen()

    def _build_ui(self):
        root = QWidget()
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(10, 10, 10, 10)
        outer.setSpacing(8)

        # Top artifact selector bar.
        files = QGridLayout()
        files.setSpacing(6)
        self.image_input = QLineEdit()
        self.image_input.setPlaceholderText("Path to raw ARM Linux Image...")
        image_btn = QPushButton("Image...")
        image_btn.clicked.connect(lambda: self._browse_file(self.image_input))

        self.sd_input = QLineEdit()
        self.sd_input.setPlaceholderText("Optional virtual SD image (not connected to silicon)")
        sd_btn = QPushButton("SD...")
        sd_btn.clicked.connect(lambda: self._browse_file(self.sd_input))

        self.nor_input = QLineEdit()
        self.nor_input.setPlaceholderText("Optional 4 MiB virtual NOR image")
        nor_btn = QPushButton("NOR...")
        nor_btn.clicked.connect(lambda: self._browse_file(self.nor_input))

        self.panel_box = QComboBox()
        self.panel_box.addItems(["lcd-002", "st7735s", "gc9106"])

        files.addWidget(QLabel("IMAGE"), 0, 0)
        files.addWidget(self.image_input, 0, 1)
        files.addWidget(image_btn, 0, 2)
        files.addWidget(QLabel("PANEL"), 0, 3)
        files.addWidget(self.panel_box, 0, 4)

        files.addWidget(QLabel("SD"), 1, 0)
        files.addWidget(self.sd_input, 1, 1)
        files.addWidget(sd_btn, 1, 2)
        files.addWidget(QLabel("NOR"), 1, 3)
        files.addWidget(self.nor_input, 1, 4)
        files.addWidget(nor_btn, 1, 5)
        outer.addLayout(files)

        # Control bar.
        controls = QHBoxLayout()
        self.btn_load = QPushButton("LOAD")
        self.btn_start = QPushButton("START")
        self.btn_pause = QPushButton("PAUSE")
        self.btn_reset = QPushButton("RESET")
        self.btn_pause.setEnabled(False)
        self.btn_start.setEnabled(False)
        self.btn_reset.setEnabled(False)

        self.btn_load.clicked.connect(self.load_guest)
        self.btn_start.clicked.connect(self.start_guest)
        self.btn_pause.clicked.connect(self.pause_guest)
        self.btn_reset.clicked.connect(self.reset_guest)

        self.profile_box = QComboBox()
        self.profile_box.addItems(["accelerated", "strict"])
        self.state_label = QLabel("STATE: IDLE")
        self.led_label = QLabel("KPLED: UNKNOWN")
        controls.addWidget(self.btn_load)
        controls.addWidget(self.btn_start)
        controls.addWidget(self.btn_pause)
        controls.addWidget(self.btn_reset)
        controls.addWidget(QLabel("PROFILE"))
        controls.addWidget(self.profile_box)
        controls.addStretch(1)
        controls.addWidget(self.led_label)
        controls.addWidget(self.state_label)
        outer.addLayout(controls)

        # Middle workspace: display + keypad on left, serial + diagnostics on right.
        middle = QHBoxLayout()
        middle.setSpacing(12)

        left = QVBoxLayout()
        disp_title = QLabel("LCD 128x160 RGB565 (ACTUAL GUEST PIXELS)")
        disp_title.setObjectName("panelTitle")
        left.addWidget(disp_title)

        self.screen = QLabel()
        self.screen.setObjectName("screenFrame")
        self.screen.setFixedSize(
            VirtualLcdPanel.WIDTH * self.DISPLAY_SCALE + 4,
            VirtualLcdPanel.HEIGHT * self.DISPLAY_SCALE + 4,
        )
        self.screen.setAlignment(Qt.AlignmentFlag.AlignCenter)
        left.addWidget(self.screen, alignment=Qt.AlignmentFlag.AlignLeft)

        kpd_title = QLabel("VIRTUAL KEYPAD (20 VERIFIED KEYS; 1+2 ROLLOVER UNRESOLVED)")
        kpd_title.setObjectName("panelTitle")
        left.addWidget(kpd_title)

        grid = QGridLayout()
        grid.setSpacing(4)
        for index, (label, word, bit, _code) in enumerate(VIRTUAL_KEYS):
            button = QPushButton(label)
            button.pressed.connect(lambda w=word, b=bit: self._key_event(w, b, True))
            button.released.connect(lambda w=word, b=bit: self._key_event(w, b, False))
            grid.addWidget(button, index // 3, index % 3)
        left.addLayout(grid)
        left.addStretch(1)
        middle.addLayout(left)

        right = QVBoxLayout()
        serial_title = QLabel("USB SERIAL CONSOLE")
        serial_title.setObjectName("panelTitle")
        right.addWidget(serial_title)
        self.serial_log = QPlainTextEdit()
        self.serial_log.setReadOnly(True)
        self.serial_log.setFont(QFont("monospace", 10))
        right.addWidget(self.serial_log, stretch=2)

        tx_row = QHBoxLayout()
        self.tx_input = QLineEdit()
        self.tx_input.setPlaceholderText("Command (queued for EP1 OUT when connected)...")
        self.tx_input.returnPressed.connect(self._send_serial)
        tx_btn = QPushButton("SEND")
        tx_btn.clicked.connect(self._send_serial)
        tx_row.addWidget(self.tx_input)
        tx_row.addWidget(tx_btn)
        right.addLayout(tx_row)

        stats_title = QLabel("EXECUTION STATS & DIAGNOSTICS")
        stats_title.setObjectName("panelTitle")
        right.addWidget(stats_title)
        self.stats_log = QPlainTextEdit()
        self.stats_log.setReadOnly(True)
        self.stats_log.setFont(QFont("monospace", 10))
        right.addWidget(self.stats_log, stretch=1)
        middle.addLayout(right, stretch=1)

        outer.addLayout(middle, stretch=1)

    def _browse_file(self, target: QLineEdit):
        path, _ = QFileDialog.getOpenFileName(self, "Select file")
        if path:
            target.setText(path)

    def load_guest(self):
        image_path = Path(self.image_input.text().strip())
        if not image_path.is_file():
            self._set_error("Image file not found: %s" % image_path)
            return
        image = image_path.read_bytes()
        if not image or IMAGE_BASE + len(image) > 0x00200000:
            self._set_error("Invalid Image size: %d bytes" % len(image))
            return

        nor_path = self.nor_input.text().strip() or None
        sd_path = self.sd_input.text().strip() or None
        from .bus import MsdcController
        from .sdcard import VirtualSdCard
        from .storage import VirtualSdImage
        if sd_path is not None:
            sd_store = VirtualSdImage(sd_path, readonly=True)
            card = VirtualSdCard(image=sd_store, high_capacity=True, present=True)
            msdc = MsdcController(card=card, r2_register_order=MsdcController.VERIFIED_A3_R2_ORDER)
        else:
            card = VirtualSdCard(image=None, high_capacity=True, present=False)
            msdc = MsdcController(card=card)
        memory = AddressSpace.mt6261(nor_path)
        self.cpu = ArmCpu(
            memory=memory,
            instructions_per_tick=self.config.instructions_per_tick,
            usb_host_reset=True,
            usb_host_enumerate=True,
            usb_host_serial=True,
            usb_host_led=True,
            msdc_controller=msdc,
            lcd_panel=self.panel_box.currentText(),
            execution_profile=self.profile_box.currentText(),
            allow_upll_word_access=True,
        )
        self.lcd = next((d for d in self.cpu.mmio.devices
                         if isinstance(d, VirtualLcdPanel)), None)
        self.led = next((d for d in self.cpu.mmio.devices
                         if isinstance(d, PmuKeypadLed)), None)
        self._seen_rx_packets = 0
        self._last_lcd_state = None
        self.cpu.write(IMAGE_BASE, image)
        tags = (5, 0x54410001, 1, 4096, 0,
                4, 0x54410002, RAM_END, 0,
                0, 0)
        self.cpu.write(ATAGS_BASE, struct.pack("<11I", *tags))
        from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2
        self.cpu.set_reg(UC_ARM_REG_CPSR, 0xD3)
        self.cpu.set_reg(UC_ARM_REG_R0, 0)
        self.cpu.set_reg(UC_ARM_REG_R1, MACHINE_ID)
        self.cpu.set_reg(UC_ARM_REG_R2, ATAGS_BASE)
        self.current_pc = IMAGE_BASE
        self.last_error = ""
        self.started_at = time.monotonic()
        self.running = False
        self.btn_start.setEnabled(True)
        self.btn_pause.setEnabled(False)
        self.btn_reset.setEnabled(True)
        self.state_label.setText("STATE: LOADED")
        self.serial_log.appendPlainText("[loaded] %s (%d bytes)" % (image_path.name, len(image)))
        self._refresh_screen()
        self._refresh_stats()

    def start_guest(self):
        if self.cpu is None or self.running:
            return
        self.running = True
        self._stop_event.clear()
        self.btn_start.setEnabled(False)
        self.btn_pause.setEnabled(True)
        self.state_label.setText("STATE: RUNNING (%s)" % self.cpu.execution_profile.upper())
        self._worker = None
        self._step_timer.start()
        self.timer.start()

    def pause_guest(self):
        self.running = False
        self._stop_event.set()
        self._step_timer.stop()
        self.timer.stop()
        if self._worker is not None and self._worker.is_alive():
            self._worker.join(timeout=2.0)
        self._worker = None
        self.btn_start.setEnabled(self.cpu is not None)
        self.btn_pause.setEnabled(False)
        if not self.last_error:
            self.state_label.setText("STATE: PAUSED")
        self._refresh_ui()

    def reset_guest(self):
        self.pause_guest()
        self.load_guest()

    def _step_guest(self):
        from unicorn.arm_const import UC_ARM_REG_PC
        if not self.running or self._stop_event.is_set() or self.cpu is None:
            self._step_timer.stop()
            return
        try:
            with self._cpu_lock:
                self.cpu.run(self.current_pc, count=self.config.step_quantum)
                self.current_pc = self.cpu.reg(UC_ARM_REG_PC)
        except CpuFault as exc:
            self._on_worker_fault(str(exc))

    def _worker_loop(self):
        # Kept for compatibility; cooperative QTimer stepping avoids Qt/GIL starvation.
        self._step_guest()

    def _on_worker_fault(self, message: str):
        self._set_error(message)
        self.pause_guest()
        self.state_label.setText("STATE: FAULT")

    def _refresh_ui(self):
        self._refresh_screen()
        self._refresh_serial()
        self._refresh_stats()

    def _refresh_serial(self):
        if self.cpu is None or self.cpu.usb is None:
            return
        packets = getattr(self.cpu.usb, "host_ep1_in_packets", None)
        if not packets:
            return
        while self._seen_rx_packets < len(packets):
            chunk = packets[self._seen_rx_packets].decode("utf-8", errors="replace")
            self._seen_rx_packets += 1
            self.serial_log.insertPlainText(chunk.replace("\r\n", "\n").replace("\r", ""))
            self.serial_log.ensureCursorVisible()

    def _key_event(self, word: int, bit: int, pressed: bool):
        if self.cpu is None or self.cpu.keypad is None:
            return
        with self._cpu_lock:
            self.cpu.keypad.schedule_key(word, bit, pressed, self.cpu.instruction_count)

    def keyPressEvent(self, event):
        coord = HOST_KEY_MAP.get(event.key())
        if coord is not None and not event.isAutoRepeat() and not self.tx_input.hasFocus():
            self._key_event(coord[0], coord[1], True)
            event.accept()
            return
        super().keyPressEvent(event)

    def keyReleaseEvent(self, event):
        coord = HOST_KEY_MAP.get(event.key())
        if coord is not None and not event.isAutoRepeat() and not self.tx_input.hasFocus():
            self._key_event(coord[0], coord[1], False)
            event.accept()
            return
        super().keyReleaseEvent(event)

    def closeEvent(self, event):
        self.pause_guest()
        super().closeEvent(event)

    def _send_serial(self):
        text = self.tx_input.text()
        if not text:
            return
        self.tx_input.clear()
        payload = (text + "\n").encode("ascii", errors="replace")
        if self.cpu and self.cpu.usb and hasattr(self.cpu.usb, "serial_commands"):
            self.cpu.usb.serial_commands.append(payload)
            self.serial_log.appendPlainText("> %s" % text)
        else:
            self.serial_log.appendPlainText("[not connected] %s" % text)

    def _set_error(self, message: str):
        self.last_error = message
        self.stats_log.appendPlainText("ERROR: %s" % message)

    def _refresh_screen(self):
        if self.lcd is None:
            self._last_lcd_state = None
            self.screen.setText("NO GUEST\n128x160")
            return
        lcd_state = (bool(self.lcd.display_on),
                     int(self.lcd.command_count),
                     int(self.lcd.data_byte_count))
        if lcd_state == self._last_lcd_state:
            return
        self._last_lcd_state = lcd_state
        img = rgb565_be_to_qimage(self.lcd.framebuffer)
        scaled = QPixmap.fromImage(img).scaled(
            VirtualLcdPanel.WIDTH * self.DISPLAY_SCALE,
            VirtualLcdPanel.HEIGHT * self.DISPLAY_SCALE,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.FastTransformation,
        )
        self.screen.setPixmap(scaled)

    def _refresh_stats(self):
        if self.cpu is None:
            self.stats_log.setPlainText("No guest loaded.")
            return
        elapsed = max(0.0, time.monotonic() - self.started_at)
        gpt = self.cpu.gpt
        led_state = "UNKNOWN"
        if self.led is not None and self.led.value is not None:
            led_state = "ON" if self.led.value else "OFF"
        self.led_label.setText("KPLED: %s" % led_state)
        lines = [
            "PC:          0x%08x" % self.current_pc,
            "Instructions: %d" % self.cpu.instruction_count,
            "Host elapsed: %.2f s" % elapsed,
            "IRQ count:    %d" % self.cpu.irq_deliveries,
            "GPT1 ticks:   %d" % (gpt.timer_events if gpt else 0),
            "GPT4 counter: 0x%08x" % (gpt.gpt4_dat if gpt else 0),
            "LCD on:       %s (cmds=%d, data=%d)" % (
                self.lcd.display_on if self.lcd else False,
                self.lcd.command_count if self.lcd else 0,
                self.lcd.data_byte_count if self.lcd else 0,
            ),
            "Fault/MMIO:   %s" % (self.last_error or "none"),
        ]
        self.stats_log.setPlainText("\n".join(lines))


def run_frontend(initial_image: str | None = None) -> int:
    app = QApplication.instance() or QApplication([])
    window = LavEmuWindow(initial_image=initial_image)
    window.show()
    return app.exec()
