"""Offline stock AP tests. No IRQ, DSP execution or physical output."""
import json
import os
from pathlib import Path
import unittest

from stock_replay import alice, report


class ReplayTests(unittest.TestCase):
    def test_reject_unrecognized_input_before_decode(self):
        with self.assertRaisesRegex(ValueError, 'digest'):
            alice(bytes(256))

    @unittest.skipUnless(os.getenv('MT6261_STOCK_DUMP'), 'optional private image')
    def test_regenerate_metadata(self):
        result = report(Path(os.environ['MT6261_STOCK_DUMP']))
        saved = Path(__file__).resolve().parents[2] / 'docs/audio/dsp-replay.json'
        self.assertEqual(result, json.loads(saved.read_text()))
        self.assertEqual([r['selector'] for r in result['branches']], [24, 24])
        self.assertEqual([r['handler_arg'] for r in result['lanes']],
                         [5, 5, 5, None, None, 0x8888, None])
        c12, = [r for r in result['segments'] if (r['selector'], r['bank']) == (6001, 3)]
        self.assertEqual((c12['aperture'], c12['bytes']), ('0x82130800', 3066))
        self.assertIn('written_sha256', c12)
        init, ready, wrong, absent = result['cases']
        self.assertEqual((init['ctrl_input'], init['ctrl_output']), (1, 1))
        self.assertEqual(init['pointers_after'], [16, 32])
        self.assertEqual((ready['ctrl_input'], ready['ctrl_output']), (2, 4))
        self.assertEqual(ready['saved_geometry'], [32, 16, 48])
        self.assertEqual(ready['pointers_after'], [0, 0])
        for miss in (wrong, absent):
            self.assertEqual((miss['pending'], miss['ctrl_output']), (0, 2))
        for hit in (init, ready):
            self.assertEqual((hit['pending'], hit['pending_after']), (1, 0))
