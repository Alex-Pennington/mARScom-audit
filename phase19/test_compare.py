import unittest
from compare import overlap


class Intervals(unittest.TestCase):
    def test_clip_and_merge(self):
        # Unordered, overlapping, nested and disjoint intervals from two DBs.
        wal = [('A', 18, 7, 1), ('B', 11, 5, 4), ('A', 6, 7, 0),
               ('A', 12, 1, 0), ('B', 21, 4, 0)]
        self.assertEqual(overlap(10, 20, wal), 8)
        self.assertEqual(overlap(16, 18, wal), 0)
        self.assertEqual(overlap(10, 20, []), 0)


if __name__ == '__main__':
    unittest.main()
