import unittest
from pathlib import Path
from copy import deepcopy
from paired import summarize, lines


class Extended(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = lines(Path(__file__).resolve().parent/'evidence/extended.jsonl')

    def test_arms(self):
        result = summarize(self.rows)
        self.assertEqual(sum(result['status_pairs'].values()),32)
        for group in result['arms'].values():
            self.assertEqual(group['passing']['total']+group['spikes']['total'],3200)
            self.assertEqual(group['passing']['control']+group['spikes']['control'],1600)

    def test_short(self):
        with self.assertRaisesRegex(ValueError,'incomplete'):
            summarize(self.rows[:-1])

    def test_counter(self):
        for mutation in ([-1,1],[1,2,3],[True,0]):
            rows = deepcopy(self.rows)
            rows[-1]['client_ns'][0] = mutation
            with self.assertRaisesRegex(ValueError,'counters'):
                summarize(rows)


if __name__ == '__main__':
    unittest.main()
