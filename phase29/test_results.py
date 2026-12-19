import unittest
from verify import leg,summary,marks
from phase29.collect import correlate


def sample():
    row={'tx':{'enqueue':{'end':100},'inbox':{'lock':1000,'acquired':1040,'end':1200},
               'frame_ack':{'lock':2100,'acquired':2100}},'legs':{}}
    for i,k in enumerate(('inbox','frame_ack')):
        h=dict(zip(marks,[200,300,400,600,700,800,900,1000]))
        row['legs'][k]=dict(**{s:t+1100*i for s,t in h.items()},
                            scheduler=10,dispatch=50,queue=10,port=10,receive=10,locks=60,chunks=6)
    row['attempt']=dict(lock=420,acquired=430,start=440,begin=460,end=560,cpu=10,
                        wait=40,commit_wait=35,wal=80,wal_cpu=5,wal_wait=30,calls=1,other=0)
    return row


class Handoff(unittest.TestCase):
    def test_two_legs(self):
        x=sample()
        a,b=(leg(x,k) for k in ('inbox','frame_ack'))
        self.assertEqual((a['total'],b['total']),(.0009,.0009))
        self.assertEqual((a['prior_locks'],b['prior_locks']),(.00002,.00006))
        self.assertEqual((a['attempt'],b['attempt']),(.0001,0))
        self.assertEqual(a['wait'],.00009)  # includes dispatch, never re-add commit wait

    def test_malformed(self):
        for k,v in [('signal',99),('last',999),('post',801),('chunks',0),('locks',20),('locks',180),
                    ('dispatch',39),('queue',-1)]:
            x=sample()
            x['legs']['inbox'][k]=v
            with self.assertRaises(ValueError):
                leg(x,'inbox')
        for k,v in [('begin',390),('end',601),('wal',101),('wal_wait',36),('calls',0)]:
            x=sample()
            x['attempt'][k]=v
            with self.assertRaises(ValueError):
                leg(x,'inbox')

    def test_duplicate_or_foreign(self):
        event='HOP29 A-1 R '+' '.join(['1']*15)
        for lines in ([event,event],[event.replace('A-1','A-2')],[event.replace(' R ',' E ')]):
            with self.assertRaises((ValueError,KeyError)):
                correlate({'A-1':{'origin':0}},lines)

    def test_equal_policy_weight(self):
        v=leg(sample(),'inbox')
        result=summary([v]*570+[dict(v,total=8,wait=5,largest='wake')]*30)
        self.assertEqual(result['upper_leaders'],{'wake':30})
        self.assertEqual(result['upper_wait_half'],30)
        self.assertEqual(result['tails'],0)

    def test_tail_and_overlap(self):
        v=leg(sample(),'inbox')
        result=summary([v,dict(v,total=10,attempt_wal=8,wait=6)])
        self.assertEqual((result['tails'],result['wal_half'],result['wait_half']),(1,1,1))


if __name__=='__main__':
    unittest.main()
