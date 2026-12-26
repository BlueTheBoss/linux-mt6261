import io
import unittest
import wave

from lavemu.audio import (
    CHANNELS,
    PERIOD_BYTES,
    PERIOD_SAMPLES,
    PLAYBACK_LIMIT,
    SAMPLE_RATE,
    SAMPLE_WIDTH,
    SyntheticPcm,
)


class SyntheticPcmTests(unittest.TestCase):
    def test_play_and_playback_persists_across_restart(self):
        pcm = SyntheticPcm()
        first = bytes(range(160))
        pcm.exchange(1, b"")
        self.assertEqual(pcm.exchange(2, first), b"")
        self.assertEqual(pcm.playback, first)
        pcm.exchange(4, b"")
        pcm.exchange(1, b"")
        second = bytes(reversed(range(160)))
        pcm.exchange(2, second)
        self.assertEqual(pcm.playback, first + second)

    def test_capture_is_exact_and_independent(self):
        pcm = SyntheticPcm()
        with self.assertRaises(ValueError):
            pcm.exchange(3, b"")
        pcm.start()
        captured = pcm.exchange(3, b"")
        expected = b"".join((i * 101 - 4000).to_bytes(2, "little", signed=True)
                            for i in range(PERIOD_SAMPLES))
        self.assertEqual(captured, expected)
        self.assertEqual(pcm.capture, expected)
        self.assertEqual(pcm.playback, b"")
        with self.assertRaises(ValueError):
            pcm.start()
        pcm.exchange(2, bytes(PERIOD_BYTES))
        self.assertEqual(pcm.capture, expected)

    def test_tick_underrun_recovers_with_silence(self):
        pcm = SyntheticPcm()
        pcm.start()
        self.assertEqual(pcm.tick(), bytes(PERIOD_BYTES))
        self.assertEqual(pcm.underruns, 1)
        self.assertEqual(pcm.playback, bytes(PERIOD_BYTES))
        pcm.exchange(2, b"\x34\x12" * PERIOD_SAMPLES)
        self.assertEqual(pcm.underruns, 1)

    def test_overrun_drops_oldest_and_recovers(self):
        pcm = SyntheticPcm()
        pcm.start()
        a, b, c = (bytes([x]) * PERIOD_BYTES for x in (1, 2, 3))
        pcm.queue_period(a)
        pcm.queue_period(b)
        pcm.queue_period(c)
        self.assertEqual(pcm.overruns, 1)
        self.assertEqual(pcm.queued_periods, 2)
        self.assertEqual(pcm.tick(), b)
        self.assertEqual(pcm.tick(), c)
        self.assertEqual(pcm.playback, b + c)

    def test_stop_done_and_reset(self):
        pcm = SyntheticPcm()
        pcm.exchange(1, b"")
        pcm.exchange(2, bytes(PERIOD_BYTES))
        pcm.exchange(4, b"")
        pcm.exchange(5, b"")
        self.assertTrue(pcm.done)
        with self.assertRaises(ValueError):
            pcm.exchange(1, b"")
        pcm.reset()
        self.assertFalse(pcm.done)
        self.assertEqual(pcm.playback, bytes(PERIOD_BYTES))

    def test_playback_collection_is_bounded(self):
        pcm = SyntheticPcm()
        pcm.start()
        period = bytes([0x5A]) * PERIOD_BYTES
        count = PLAYBACK_LIMIT // PERIOD_BYTES + 2
        for _ in range(count):
            pcm.exchange(2, period)
            pcm.exchange(3, b"")
        self.assertEqual(len(pcm.capture), PLAYBACK_LIMIT)
        self.assertEqual(len(pcm.playback), PLAYBACK_LIMIT)
        self.assertEqual(pcm.playback, (period * count)[-PLAYBACK_LIMIT:])

    def test_wav_export_has_independent_capture_payload(self):
        pcm = SyntheticPcm()
        pcm.start()
        capture = pcm.exchange(3, b"")
        output = io.BytesIO()
        pcm.export_wav(output, capture=True)
        output.seek(0)
        with wave.open(output, "rb") as wav:
            self.assertEqual(wav.getnchannels(), CHANNELS)
            self.assertEqual(wav.getsampwidth(), SAMPLE_WIDTH)
            self.assertEqual(wav.getframerate(), SAMPLE_RATE)
            self.assertEqual(wav.getnframes(), PERIOD_SAMPLES)
            self.assertEqual(wav.readframes(PERIOD_SAMPLES), capture)

    def test_invalid_ops_and_states_raise_value_error(self):
        pcm = SyntheticPcm()
        cases = [(0, b""), (1, b"x"), (2, bytes(159)), (2, bytearray(160)),
                 (3, b"x"), (4, b"x"), (5, b"x"), (99, b""), (True, b"")]
        for op, data in cases:
            with self.subTest(op=op, data_type=type(data).__name__):
                with self.assertRaises(ValueError):
                    pcm.exchange(op, data)
        with self.assertRaises(ValueError):
            pcm.exchange(2, bytes(PERIOD_BYTES))
        pcm.start()
        with self.assertRaises(ValueError):
            pcm.exchange(5, b"")
        pcm.stop()
        with self.assertRaises(ValueError):
            pcm.tick()


if __name__ == "__main__":
    unittest.main()
