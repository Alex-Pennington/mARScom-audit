"""Guard the boundaries without running a station."""
import csv
from pathlib import Path
import tempfile
import unittest

import audit


class Gates(unittest.TestCase):
    def test_review_and_hard_limits(self):
        self.assertEqual(audit.classify(8, 11), 'pass')
        self.assertEqual(audit.classify(8, 11.1), 'review')
        self.assertEqual(audit.classify(8, 60, 60), 'review')
        self.assertEqual(audit.classify(8, 60.1, 60), 'fail')
        self.assertEqual(audit.classify(63, 63.1, 63), 'fail')

    def test_invalid_samples(self):
        for value in (0, -1, float('inf'), float('nan')):
            with self.assertRaises(ValueError):
                audit.classify(1, value)

    def test_missing_duplicate_or_extra(self):
        source = audit.rows(audit.HERE/'app-reference.csv')
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'trials.csv'
            for changed in (source[:-1], source+[source[0]], [source[-1]]+source[1:]):
                audit.write(path, changed)
                with self.assertRaises(ValueError):
                    audit.app_samples(path)

    def test_gap_is_not_a_pass(self):
        data = [dict(layer='L4', decision='fail'), dict(layer='L4', decision='pass')]
        measured, missing = audit.summarize(data, 'layer', ['L4','L5'])
        self.assertEqual(measured['fail'], 1)
        self.assertEqual(missing['gap'], 1)
        self.assertEqual(missing['pass'], 0)


if __name__ == '__main__':
    unittest.main()
