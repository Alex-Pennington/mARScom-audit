import unittest
from verify import diagnostic, historical, here, lines, overlaps, rank, release


class Evidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=lines(here/'evidence/local.jsonl')

    def setUp(self):
        from copy import deepcopy
        self.p=deepcopy(self.rows[0]['probe'])
        self.r=self.p['samples'][0]

    def rejects(self,reason):
        with self.assertRaisesRegex(ValueError,reason):
            diagnostic(self.p,1)

    def test_prior(self):
        self.assertEqual(len(historical()),43)

    def test_percentile(self):
        self.assertEqual(rank(list(range(25,0,-1))),(24,2))

    def test_overlap_boundaries(self):
        windows=[[[1,3],[6,9]],[[10,12]]]
        self.assertFalse(overlaps(windows,3,6))
        self.assertTrue(overlaps(windows,2,6))
        self.assertTrue(overlaps(windows,4,7))
        self.assertTrue(overlaps(windows,10,11))
        self.assertTrue(overlaps(windows,0,14))

    def test_missing_message(self):
        self.p['samples'].pop()
        self.rejects('diagnostic shape')

    def test_precedence(self):
        self.r['mode']='ACP127-P'
        self.rejects('message order')

    def test_wrong_batch(self):
        self.r['batch']=2
        self.rejects('message order')

    def test_bad_offset(self):
        self.r['offset']=1
        self.rejects('client timeline')

    def test_missing_wal(self):
        self.r['flushes']['inbox'].pop()
        self.rejects('flush count')

    def test_wrong_wal_duration(self):
        self.r['flushes']['enqueue'][0][1]-=1
        self.rejects('WAL duration')

    def test_wal_outside_commit(self):
        self.r['flushes']['frame_ack'][0][0]=0
        self.rejects('WAL order')

    def test_writer_cutoff(self):
        self.p['writers'][0].pop()
        self.rejects('writer coverage')

    def test_reversed_writer(self):
        self.p['writers'][1].reverse()
        self.rejects('writer order')

    def test_client_rotation(self):
        with self.assertRaisesRegex(ValueError,'client rotation'):
            release('local',self.rows[1:])


if __name__=='__main__':
    unittest.main()
