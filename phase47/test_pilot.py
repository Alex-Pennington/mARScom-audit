from pathlib import Path
from copy import deepcopy
import unittest

from score import analyze, lines

class Pilot(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = lines(Path(__file__).resolve().parent/'evidence/pilot.jsonl')

    def test_incomplete(self):
        with self.assertRaisesRegex(ValueError, 'incomplete'):
            analyze(self.rows[:-1])

    def test_mismatched(self):
        for field, value in [('writer_io','idle'), ('slice_ns',100001), ('cpus',[0,1])]:
            with self.subTest(field=field):
                rows = deepcopy(self.rows)
                rows[0][field] = value
                with self.assertRaises(ValueError):
                    analyze(rows)

    def test_no_progress(self):
        rows = deepcopy(self.rows)
        rows[0]['writers'][0]['cycles'] = []
        with self.assertRaisesRegex(ValueError, 'progress'):
            analyze(rows)

    def test_observation(self):
        rows = deepcopy(self.rows)
        rows[0]['endpoints']['status'][0] = 0
        with self.assertRaisesRegex(ValueError, 'clock'):
            analyze(rows)

    def test_boundary(self):
        rows = deepcopy(self.rows)
        rows[0]['status'][40] = 1.946039
        n = len(analyze(rows)['default']['status_spikes'])
        rows[0]['status'][40] += 0.000001
        self.assertEqual(len(analyze(rows)['default']['status_spikes']), n+1)


if __name__ == '__main__':
    unittest.main()
