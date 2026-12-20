from pathlib import Path
import tempfile
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from phase16.window import capacity_limit


class Host(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.membership = self.root / 'membership'
        self.membership.write_text('0::/\n')
        (self.root / 'cgroup.controllers').write_text('cpu io memory\n')

    def limit(self):
        return capacity_limit(self.root, self.membership)

    def test_bare(self):
        self.assertEqual(self.limit(), float('inf'))

    def test_quota(self):
        (self.root / 'cpu.max').write_text('150000 100000')
        self.assertEqual(self.limit(), 1.5)

    def test_nested(self):
        (self.root / 'user' / 'scope').mkdir(parents=True)
        (self.root / 'user' / 'cpu.max').write_text('250000 100000')
        (self.root / 'user' / 'scope' / 'cpu.max').write_text('max 100000')
        self.membership.write_text('0::/user/scope\n')
        self.assertEqual(self.limit(), 2.5)

    def test_unknown(self):
        (self.root / 'cgroup.type').write_text('domain')
        with self.assertRaises(FileNotFoundError):
            self.limit()

    def test_unavailable(self):
        self.membership.write_text('0::/missing\n')
        with self.assertRaises(ValueError):
            self.limit()


if __name__ == '__main__':
    unittest.main()
