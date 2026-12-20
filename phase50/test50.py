import unittest
from sample import disk, pressure


class Counters(unittest.TestCase):
    def test_disk(self):
        self.assertEqual(disk(b'1 2 3 4 5 6 7 8 9 10 11 12'),(9,11,7,5))
        with self.assertRaises(ValueError):
            disk(b'1 2')

    def test_psi(self):
        self.assertEqual(pressure(b'some avg10=0 total=234\nfull avg10=0 total=12\n'),
                         {b'some':234,b'full':12})


if __name__=='__main__':
    unittest.main()
