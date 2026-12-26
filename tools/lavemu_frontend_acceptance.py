#!/usr/bin/env python3
"""Bounded visible-desktop acceptance for LavEmu with a real Linux Image."""

import argparse
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "emulator"))


def run(image_path: Path, deadline_seconds: float = 90.0):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QPushButton
    from lavemu.frontend import LavEmuWindow

    app = QApplication.instance() or QApplication([])
    window = LavEmuWindow(initial_image=str(image_path))
    checks = {}
    screenshot = ROOT / "build/out/lavemu-frontend-live.png"
    try:
        window.show()
        checks["visible_window"] = bool(
            window.isVisible() and QTest.qWaitForWindowExposed(window, 5000))
        checks["desktop_platform"] = app.platformName() not in ("offscreen", "minimal")

        QTest.mouseClick(window.btn_load, Qt.MouseButton.LeftButton)
        QTest.qWait(50)
        checks["loaded_actual_guest"] = (
            window.cpu is not None and window.state_label.text() == "STATE: LOADED")
        checks["live_lcd_widget"] = (
            window.lcd is not None and window.screen.pixmap() is not None)

        scheduled = []
        if window.cpu is not None and window.cpu.keypad is not None:
            keypad = window.cpu.keypad
            original_schedule = keypad.schedule_key

            def capture_schedule(word, bit, pressed, tick):
                scheduled.append((word, bit, pressed))
                return original_schedule(word, bit, pressed, tick)

            keypad.schedule_key = capture_schedule
            one_button = next(
                button for button in window.findChildren(QPushButton)
                if button.text() == "1")
            QTest.mouseClick(one_button, Qt.MouseButton.LeftButton)
            window.tx_input.clearFocus()
            window.setFocus()
            QTest.keyPress(window, Qt.Key.Key_2)
            QTest.keyRelease(window, Qt.Key.Key_2)
        checks["keypad_and_keyboard_input"] = scheduled == [
            (1, 3, True), (1, 3, False), (1, 9, True), (1, 9, False)]

        for cmd in ("help", "ledon", "ledoff"):
            window.tx_input.setText(cmd)
            QTest.keyClick(window.tx_input, Qt.Key.Key_Return)
        queued = (window.cpu is not None and window.cpu.usb is not None and
                  b"help\n" in window.cpu.usb.serial_commands and
                  b"ledon\n" in window.cpu.usb.serial_commands and
                  b"ledoff\n" in window.cpu.usb.serial_commands)
        checks["serial_input_queue"] = queued

        initial_cpu = window.cpu
        QTest.mouseClick(window.btn_start, Qt.MouseButton.LeftButton)
        started = time.monotonic()
        observed_led = False
        while time.monotonic() - started < deadline_seconds:
            app.processEvents()
            if window.led is not None:
                events = window.led.events
                writes = [event.get("value") for event in events
                          if event.get("operation") == "write" and "indicator" in event]
                observed_led = writes[-2:] == [3, 0]
            instructions = window.cpu.instruction_count if window.cpu else 0
            if window._seen_rx_packets > 0 and observed_led:
                break
            if window.last_error:
                break
            QTest.qWait(25)
        checks["guest_progress"] = bool(
            window.cpu is not None and window.cpu.instruction_count > 0)
        checks["lcd_guest_active"] = bool(
            window.lcd is not None and window.lcd.display_on)
        checks["led_events_rendered"] = observed_led
        checks["serial_output_rendered"] = window._seen_rx_packets > 0
        checks["worker_error_free"] = not bool(window.last_error)
        first_progress = window.cpu.instruction_count if window.cpu else 0
        led_value = window.led.value if window.led is not None else None

        QTest.mouseClick(window.btn_pause, Qt.MouseButton.LeftButton)
        checks["pause_and_worker_cleanup"] = (
            not window.running and not window.timer.isActive() and
            (window._worker is None or not window._worker.is_alive()) and
            window.state_label.text() == "STATE: PAUSED")

        QTest.mouseClick(window.btn_start, Qt.MouseButton.LeftButton)
        QTest.qWait(200)
        resumed_progress = window.cpu.instruction_count if window.cpu else 0
        QTest.mouseClick(window.btn_pause, Qt.MouseButton.LeftButton)
        checks["resume"] = resumed_progress > first_progress

        reset_source = window.cpu
        QTest.mouseClick(window.btn_reset, Qt.MouseButton.LeftButton)
        checks["reset"] = (
            window.cpu is not None and window.cpu is not reset_source and
            window.cpu.instruction_count == 0 and
            window.state_label.text() == "STATE: LOADED")

        window.grab().save(str(screenshot))
        checks["desktop_screenshot"] = screenshot.is_file() and screenshot.stat().st_size > 0
        QTest.mouseClick(window.btn_start, Qt.MouseButton.LeftButton)
        QTest.qWait(100)
        window.close()
        app.processEvents()
        checks["shutdown_and_worker_cleanup"] = (
            not window.isVisible() and not window.running and
            (window._worker is None or not window._worker.is_alive()))

        return {
            "schema": "lavemu-visible-frontend-acceptance-v1",
            "passed": all(checks.values()),
            "state": "EMULATOR_VALIDATED" if all(checks.values()) else "FAILED",
            "platform": app.platformName(),
            "image": str(image_path),
            "image_sha256": _sha256(image_path),
            "instruction_count_at_pause": first_progress,
            "keypad_led": led_value,
            "last_error": window.last_error,
            "serial_output_tail": window.serial_log.toPlainText()[-1000:],
            "screenshot": str(screenshot),
            "checks": checks,
            "elapsed_seconds_host_only": round(time.monotonic() - started, 3),
            "hardware_verified": False,
        }
    finally:
        if window.isVisible():
            window.close()
        app.processEvents()


def _sha256(path: Path):
    import hashlib

    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--image", required=True, type=Path)
    parser.add_argument("--deadline", type=float, default=90.0)
    args = parser.parse_args()
    try:
        result = run(args.image.resolve(), args.deadline)
    except Exception as exc:
        result = {
            "schema": "lavemu-visible-frontend-acceptance-v1",
            "passed": False,
            "state": "BLOCKED",
            "image": str(args.image),
            "error": "%s: %s" % (type(exc).__name__, exc),
            "hardware_verified": False,
        }
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("passed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
