import unittest
from verify import p95, gate, LIMIT


class Checks(unittest.TestCase):
    def test_rank(self):
        self.assertEqual(p95(list(range(25,0,-1))),24)

    def test_missing_or_invalid(self):
        for bad in [[],[1]*24,[1]*26]+[[1]*24+[x] for x in (0,-1,True,float('nan'),float('inf'))]:
            with self.assertRaises(ValueError):
                p95(bad)

    def test_no_pooling(self):
        self.assertEqual(LIMIT,20.819561)
        gate([LIMIT]*6)
        with self.assertRaises(ValueError):
            gate([1]*5+[LIMIT+.000001])


if __name__=='__main__':
    unittest.main()
