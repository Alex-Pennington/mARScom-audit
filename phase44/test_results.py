from copy import deepcopy
import unittest
from verify import describe, batch, trace, history, here, lines, release
from collect import join


class Attribution(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=lines(here/'evidence/local.jsonl')

    def setUp(self):
        self.p=deepcopy(self.rows[0]['probe'])
        self.r=self.p['calls'][0]
        self.e=self.p['calls'][100]

    def test_history(self):
        peak=history()['peak']
        self.assertEqual((peak['batch'],peak['trial'],peak['ms']),(4,4,57.033911))

    def test_client_order(self):
        self.r['client'][2][2]=-1
        with self.assertRaisesRegex(ValueError,'counter order'):
            trace(self.r)

    def test_missing_event(self):
        self.e['server'].pop()
        with self.assertRaisesRegex(ValueError,'shape'):
            trace(self.e)

    def test_worker_wait(self):
        self.e['server'][-1][2]=-1
        with self.assertRaisesRegex(ValueError,'counter order'):
            trace(self.e)

    def test_response(self):
        self.r['server'][-1][0]=self.r['server'][-2][0]=self.r['client'][-1][0]+1
        with self.assertRaisesRegex(ValueError,'response order'):
            trace(self.r)

    def test_socket_identity(self):
        c=[[1,0,0,0],[100,1,0,0]]
        event=[10,20,1,0]+[2,0,0,0]*7
        for events in ([],[event,event],[event[:1]+[30]+event[2:]]):
            with self.assertRaisesRegex(ValueError,'socket'):
                join([([10,20],1,c)],events)

    def test_queued(self):
        if not self.r['queued']:
            del self.r['server'][2:5]
            self.r['queued']=1
        result=trace(self.r)
        self.assertIn('through_dequeue',result['parts'])
        self.assertNotIn('listener',result)

    def test_prelock(self):
        result=trace(self.e)
        self.assertEqual(result['before_lock'],self.e['server'][-4][0])
        self.assertEqual(result['before_lock'],result['dispatch_to_lock']+result['admission'])
        self.assertEqual(sum(result['parts'].values()),result['total'])

    def test_groups(self):
        samples=[batch(self.p)]
        status=describe(samples,1,{})
        self.assertEqual([v['count'] for v in status['split'].values()],[5,95])
        sends=describe(samples,2,{})
        self.assertEqual([v['count'] for v in sends['split'].values()],[25]*4)
        self.assertEqual(sends['worker_counters']['dispatch']['wait']['count'],100)

    def test_mixed_workload(self):
        self.r['kind']=2
        with self.assertRaisesRegex(ValueError,'workload'):
            batch(self.p)

    def test_bad_offset(self):
        self.e['offset']=0
        with self.assertRaisesRegex(ValueError,'call order'):
            batch(self.p)

    def test_writer_cutoff(self):
        self.p['writers'][0].pop()
        with self.assertRaisesRegex(ValueError,'coverage'):
            batch(self.p)

    def test_placement(self):
        self.p['cpus']=[0,1]
        with self.assertRaisesRegex(ValueError,'affinity'):
            batch(self.p)

    def test_rotation(self):
        with self.assertRaisesRegex(ValueError,'rotation'):
            release('local',self.rows[1:])


if __name__=='__main__':
    unittest.main()
