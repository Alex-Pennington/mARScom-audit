import copy
import unittest
from verify import trace


class Events(unittest.TestCase):
    def setUp(self):
        self.batches = [dict(syncs=1,samples=[
            dict(batch=b,mode='ACP127-'+'ZOPR'[i%4],trial=i//4+1,enqueue=10,received=15,
                 queued=20,selected=22,submitted=30,observed=25,committed=28,tx_callback=31,
                 tx_locked=32,inbox=26,frame_ack=35) for i in range(100)]) for b in range(1,7)]

    def test_cross_thread_overlap(self):
        r = trace(self.batches)
        self.assertEqual(r['observed_before_submit_return'],600)
        self.assertEqual(r['ack_before_callback'],600)
        self.assertEqual(r['p95_ms']['to_sender'],.003)

    def test_invalid(self):
        for change in [dict(trial=2),dict(selected=5),dict(committed=40),dict(tx_locked=29),
                       dict(queued=0),dict(observed=21),dict(inbox=14)]:
            rows = copy.deepcopy(self.batches)
            rows[0]['samples'][0].update(change)
            with self.assertRaises(ValueError):
                trace(rows)
        self.batches[-1]['syncs']=0
        with self.assertRaises(ValueError):
            trace(self.batches)


if __name__=='__main__':
    unittest.main()
