"""Exercise the timing policy separately from the replay integrity checks."""
import csv
from pathlib import Path
import shutil
import tempfile
import unittest

import check


class PolicyTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        source = Path(__file__).resolve().parent
        for name in ('control.csv', 'reference.csv', 'control-offsets.csv', 'candidate-offsets.csv'):
            shutil.copyfile(source/name, self.root/name)
        for trial in ('replay', 'repeat'):
            (self.root/trial).mkdir()
            for name in ('manifest.json', 'comparison.csv'):
                shutil.copyfile(source/trial/name, self.root/trial/name)

    def test_reject_slow_inbox_or_ack(self):
        path = self.root/'replay/comparison.csv'
        data = check.rows(path)
        for scenario in ('inbox', 'frame_ack'):
            row = next(r for r in data if r['scenario'] == scenario)
            for field in ('median_ms', 'p95_ms'):
                original = row[field]
                row[field] = '1000'
                with path.open('w') as stream:
                    writer = csv.DictWriter(stream, fieldnames=list(row))
                    writer.writeheader()
                    writer.writerows(data)
                with self.assertRaisesRegex(ValueError, field):
                    check.timings(self.root)
                row[field] = original

    def test_reject_duplicate_run(self):
        shutil.copyfile(self.root/'replay/manifest.json', self.root/'repeat/manifest.json')
        with self.assertRaisesRegex(ValueError, 'duplicate replay'):
            check.timings(self.root)


if __name__ == '__main__':
    unittest.main()
