import unittest
from verify import overlap,measure,attribute,summarize,STAGES
from phase28.collect import join


def sample():
    row=dict(batch=1,trial=1,mode='ACP127-Z',tx={},client_wait={})
    for i,k in enumerate(STAGES):
        start=i*1000000
        row['tx'][k]=dict(lock=start+100000,acquired=start+200000,start=start+300000,
                          begin=start+400000,end=start+900000,cpu=50000,wait=50000,
                          commit_wait=40000,wal=400000,wal_cpu=20000,wal_wait=30000,calls=1,other=0)
        row[k]=start+1500000
        row['client_wait'][k]=30000*(i+1)
    return row


class Delivery(unittest.TestCase):
    def test_overlapping_client(self):
        x=measure(sample())
        # Receiver can start before the send reply. Client delays are nested.
        self.assertLess(sample()['tx']['inbox']['lock'],sample()['enqueue'])
        self.assertAlmostEqual(attribute(x,'inbox')['wal'],.8)
        a=attribute(x,'frame_ack')
        self.assertAlmostEqual(a['commit'],1.5)
        self.assertAlmostEqual(a['wal_wait'],.09)
        self.assertAlmostEqual(a['observation'],.6)
        self.assertAlmostEqual(a['total'],3.5)

    def test_invalid_scope(self):
        for key,value in [('lock',0),('wal_wait',45000),('other',110000),('calls',0),
                          ('end',3000000),('cpu',-1),('wal',0)]:
            row=sample()
            row['tx']['inbox'][key]=value
            with self.assertRaises(ValueError):
                measure(row)

    def test_identity(self):
        line='TX28 A-1 E '+' '.join(['1']*13)
        for events in ([line],[line,line],[line.replace('A-1','A-2')]):
            with self.assertRaises((ValueError,KeyError)):
                join({'A-1':dict(origin=0,tx={})},events)
        with self.assertRaises(ValueError):
            summarize([dict(sample(),trial=2)])

    def test_observation_overlap(self):
        row=sample()
        for end,expected in [(2000000,0),(2700000,.3),(3100000,.5)]:
            row['inbox']=end
            self.assertAlmostEqual(overlap(row),expected)

    def test_late_ack(self):
        row=sample()
        row['frame_ack']=33000000
        x=attribute(measure(row),'frame_ack')
        self.assertEqual(x['largest'],'observation')
        self.assertAlmostEqual(x['observation'],30.1)


if __name__=='__main__':
    unittest.main()
