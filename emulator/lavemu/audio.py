"""Deterministic synthetic PCM endpoint for LavEmu host-side tests.

This module models bytes and period flow only. It has no register, timing,
codec, or hardware behavior.
"""
from __future__ import annotations

import io
import wave
from collections import deque
from typing import Deque, BinaryIO


SAMPLE_RATE = 8000
CHANNELS = 1
SAMPLE_WIDTH = 2
PERIOD_SAMPLES = 80
PERIOD_BYTES = PERIOD_SAMPLES * SAMPLE_WIDTH
QUEUE_PERIODS = 2
PLAYBACK_LIMIT = 64 * 1024


class SyntheticPcm:
    """Synthetic 8 kHz mono S16_LE playback/capture exchange endpoint."""

    def __init__(self) -> None:
        self._queue: Deque[bytes] = deque()
        self._playback = bytearray()
        self._capture = bytearray()
        self.running = False
        self.done = False
        self.underruns = 0
        self.overruns = 0

    @property
    def playback(self) -> bytes:
        """Collected playback bytes, bounded to the most recent 64 KiB."""
        return bytes(self._playback)

    @property
    def capture(self) -> bytes:
        """Independently injected synthetic capture bytes."""
        return bytes(self._capture)

    @property
    def queued_periods(self) -> int:
        return len(self._queue)

    def reset(self) -> None:
        """Clear queued periods and counters; keep prior playback/capture data."""
        self._queue.clear()
        self.running = False
        self.done = False
        self.underruns = 0
        self.overruns = 0

    def start(self) -> None:
        self._require_open()
        if self.running:
            raise ValueError("PCM already started")
        self._queue.clear()
        self.running = True

    def stop(self) -> None:
        self._require_open()
        self._queue.clear()
        self.running = False

    def tick(self) -> bytes:
        """Consume one queued period or recover an underrun with silence."""
        self._require_open()
        if not self.running:
            raise ValueError("PCM is stopped")
        if self._queue:
            period = self._queue.popleft()
        else:
            self.underruns += 1
            period = bytes(PERIOD_BYTES)
        self._collect(self._playback, period)
        return period

    def queue_period(self, period: bytes) -> None:
        """Queue one playback period; on overrun, discard the oldest one."""
        self._require_open()
        if not self.running:
            raise ValueError("PCM is stopped")
        if not isinstance(period, bytes) or len(period) != PERIOD_BYTES:
            raise ValueError(f"period must be exactly {PERIOD_BYTES} bytes")
        if len(self._queue) >= QUEUE_PERIODS:
            self.overruns += 1
            self._queue.popleft()
        self._queue.append(period)

    def inject_capture(self) -> bytes:
        """Generate and collect one capture period, independent of playback."""
        self._require_open()
        if not self.running:
            raise ValueError("PCM is stopped")
        samples = (i * 101 - 4000 for i in range(PERIOD_SAMPLES))
        period = b"".join(int(sample).to_bytes(2, "little", signed=True)
                          for sample in samples)
        self._collect(self._capture, period)
        return period

    def exchange(self, op: int, data: bytes) -> bytes:
        """Handle protocol op 1=start, 2=play, 3=capture, 4=stop, 5=done."""
        self._require_open()
        if type(op) is not int:
            raise ValueError("op must be an integer")
        if op == 1:
            self._require_empty_data(data)
            self.start()
            return b""
        if op == 2:
            if not isinstance(data, bytes) or len(data) != PERIOD_BYTES:
                raise ValueError(f"play data must be exactly {PERIOD_BYTES} bytes")
            if not self.running:
                raise ValueError("PCM is stopped")
            self.queue_period(data)
            self.tick()
            return b""
        if op == 3:
            self._require_empty_data(data)
            return self.inject_capture()
        if op == 4:
            self._require_empty_data(data)
            self.stop()
            return b""
        if op == 5:
            self._require_empty_data(data)
            if self.running:
                raise ValueError("done requires stopped PCM")
            self.done = True
            return b""
        raise ValueError(f"unsupported op: {op}")

    def wav_bytes(self, *, capture: bool = False) -> bytes:
        """Return collected playback (or capture) as a standard PCM WAV file."""
        samples = self._capture if capture else self._playback
        stream = io.BytesIO()
        with wave.open(stream, "wb") as wav:
            wav.setnchannels(CHANNELS)
            wav.setsampwidth(SAMPLE_WIDTH)
            wav.setframerate(SAMPLE_RATE)
            wav.writeframes(bytes(samples))
        return stream.getvalue()

    def export_wav(self, target: str | BinaryIO, *, capture: bool = False) -> None:
        """Write collected playback (or capture) as standard PCM WAV."""
        payload = self.wav_bytes(capture=capture)
        if hasattr(target, "write"):
            target.write(payload)
        else:
            with open(target, "wb") as output:
                output.write(payload)

    def _require_open(self) -> None:
        if self.done:
            raise ValueError("PCM exchange is already done")

    @staticmethod
    def _require_empty_data(data: bytes) -> None:
        if not isinstance(data, bytes) or data:
            raise ValueError("data must be empty bytes for this op")

    @staticmethod
    def _collect(buffer: bytearray, period: bytes) -> None:
        buffer.extend(period)
        if len(buffer) > PLAYBACK_LIMIT:
            del buffer[:len(buffer) - PLAYBACK_LIMIT]
