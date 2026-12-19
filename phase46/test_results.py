from copy import deepcopy
import unittest
from verify import history, here, lines, release, measure
from phase45.verify import batch, trace, describe
from collect import join


class Attribution(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=lines(here/'evidence/local.jsonl')

    def setUp(self):
        self.p=deepcopy(self.rows[0]['probe'])
        self.r=self.p['calls'][0]
        self.e=self.p['calls'][100]

    def test_sqlite(self):
        result=measure(self.e)
        for phase in ('enqueue','attempt','rx','ack'):
            x=result[phase]
            self.assertEqual(x['total'],sum(x[k] for k in
                ('begin','prepare','step','other_exec','commit_without_wal','wal','remaining')))

    def test_phase(self):
        del self.e['sql']['attempt']
        with self.assertRaisesRegex(ValueError,'transaction phases'):
            measure(self.e)

    def test_sync(self):
        self.e['sql']['rx'][9]=self.e['sql']['rx'][8]+1
        with self.assertRaisesRegex(ValueError,'WAL sync'):
            measure(self.e)

    def test_missing_wal(self):
        self.e['sql']['ack'][-1]=0
        with self.assertRaisesRegex(ValueError,'WAL sync'):
            measure(self.e)

    def test_bounds(self):
        self.e['sql']['attempt'][0]=0
        with self.assertRaisesRegex(ValueError,'transaction bounds'):
            measure(self.e)

    def test_route(self):
        self.e['route'][2][0]=0
        with self.assertRaisesRegex(ValueError,'route order'):
            measure(self.e)

    def test_missing_get(self):
        self.e['polls'].pop()
        with self.assertRaisesRegex(ValueError,'missing observation'):
            measure(self.e)

    def test_view(self):
        self.e['polls'][0][5]=0
        with self.assertRaisesRegex(ValueError,'get order'):
            measure(self.e)

    def test_sleep(self):
        row=self.e['polls'][0]
        row[9:]=[0,0,0]
        with self.assertRaisesRegex(ValueError,'sleep order'):
            measure(self.e)

    def test_history(self):
        self.assertEqual(len(history()),2)

    def test_missing_ack(self):
        del self.e['delivery']['ack']
        with self.assertRaisesRegex(ValueError,'delivery fields'):
            trace(self.e)

    def test_ack_order(self):
        self.e['delivery']['acked']=0
        with self.assertRaisesRegex(ValueError,'delivery order'):
            trace(self.e)

    def test_inbox_order(self):
        self.e['delivery']['inbox']=0
        with self.assertRaisesRegex(ValueError,'observation order'):
            trace(self.e)

    def test_delivery_sum(self):
        t=trace(self.e)['delivery']
        self.assertEqual(sum(t[k] for k in ('dispatch_gap','attempt_tx','to_receiver',
                         'receiver_tx','to_ack','ack_tx','ack_lag'))+self.e['server'][-4][0],t['frame_ack'])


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
        self.assertEqual(result['before_lock'],self.e['server'][-10][0])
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
