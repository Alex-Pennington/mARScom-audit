import unittest
from sample import disk, pressure
from review import Host


class Counters(unittest.TestCase):
    def test_disk(self):
        self.assertEqual(disk(b'1 2 3 4 5 6 7 8 9 10 11 12'),(9,11,7,5))
        with self.assertRaises(ValueError):
            disk(b'1 2')

    def test_psi(self):
        self.assertEqual(pressure(b'some avg10=0 total=234\nfull avg10=0 total=12\n'),
                         {b'some':234,b'full':12})


class TimeSeries(unittest.TestCase):
    def setUp(self):
        self.rows=[[i*2000000,i*2000000+1000,i,i,i*2,i,0,0,0,0,i*1000,i*500,i*200]
                   for i in range(10)]

    def test_alignment(self):
        h=Host(self.rows)
        v=h.window(3000000,5100000)
        self.assertEqual((v['span_ms'],v['nvme_peak'],v['io_pct'],v['nvme_kib']),(4,3,50,2))
        self.assertEqual(v["nvme_avg_depth"],0.5)
        # The 10 ms read has started but has not finished. It cannot predict this event.
        self.assertEqual(h.prior(10000800)['prior_nvme'],4)
        with self.assertRaises(ValueError):
            h.window(900,20000000)

    def test_reset(self):
        self.rows[-1][-1]=0
        with self.assertRaises(ValueError):
            Host(self.rows)

    def test_gap(self):
        self.assertIsNone(Host(self.rows).prior(1000000))


if __name__=='__main__':
    unittest.main()
