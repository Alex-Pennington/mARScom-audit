import json
from pathlib import Path
import unittest

from isolate import AUDIO, limits, summarize


class Check(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((Path(__file__).parent/'evidence/vm1.json').read_text())['samples']

    def test_original_boundary(self):
        limit = limits()[AUDIO]
        self.data[AUDIO] = [[limit,1]]*15
        self.assertEqual(summarize(self.data)[AUDIO]['decision'],'pass')
        self.data[AUDIO][:8] = [[limit+.001,1]]*8
        self.assertEqual(summarize(self.data)[AUDIO]['decision'],'review')

    def test_missing_control(self):
        del self.data['audio_tmpfs']
        with self.assertRaises(ValueError):
            summarize(self.data)

    def test_bad_trial(self):
        for invalid in (0, -1, float('nan'), float('inf')):
            self.data[AUDIO][0][0] = invalid
            with self.assertRaises(ValueError):
                summarize(self.data)

    def test_short_series(self):
        self.data[AUDIO].pop()
        with self.assertRaises(ValueError):
            summarize(self.data)


if __name__=='__main__':
    unittest.main()
