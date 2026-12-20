from pathlib import Path
import unittest
from analyze import messages, lines
from verify import score
from ledger import union

class Guard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = lines(Path(__file__).resolve().parents[1]/'phase47/evidence/measurements.jsonl')

    def test_distinguish_policy(self):
        with self.assertRaisesRegex(ValueError, 'expected idle'):
            score('local',self.original,idle_io=True)
        rows = [dict(b,writer_io='idle') for b in self.original]
        with self.assertRaisesRegex(ValueError, 'diagnostic'):
            score('local',rows)
        self.assertEqual(score('local',rows,idle_io=True),score('local',self.original))
        for k in ('sync48','client_ns','endpoints'):
            with self.assertRaisesRegex(ValueError,'diagnostic'):
                score('local',[dict(b,**{k:[]}) for b in rows],idle_io=True)

    def test_union(self):
        self.assertEqual(union([(40,60),(0,20),(10,25),(15,18),(60,65)]),50)
        self.assertEqual(union([]),0)

    def test_transaction_bounds(self):
        b = dict(times=[0,1,5001],delivery_client_ns=[[0,0]]*100,
                 endpoints=dict(frame_ack=[50],enqueue=[15]),
                 delivery=dict(enqueue=[0.000010]),writers=[dict(cycles=[[20,3,7]])])
        b['sync48'] = [[name[:2],t,t+2,1,0,name[2],0,0] for t,name in
                       zip([2,10,20,30,40,50],['AWI','AWI','AWS','BWI','AWK','AWI'])]
        row = next(messages(b))
        self.assertEqual([o['stage'] for o in row['operations']],['enqueue','dispatch','receive','ack'])
        self.assertEqual([o['overlapping_writer_ns'] for o in row['operations']],[0,0,0,0])
        b['writers'][0]['cycles'][0][0]=21
        self.assertEqual(next(messages(b))['operations'][1]['overlapping_writer_ns'],7)
        del b['sync48'][3]
        with self.assertRaisesRegex(ValueError,'missing commit'):
            next(messages(b))


if __name__ == '__main__':
    unittest.main()
