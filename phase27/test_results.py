import json
import unittest
from verify import status,commit,describe,here


class TestTiming(unittest.TestCase):
    def setUp(self):
        self.request=dict(entered=80,connected=110,ready=120,done=150,end=200,
                          sql=12,mutex=4,cpu=28,client_wait=0,worker_wait=4)
        with (here.parent/'phase26/evidence/local.jsonl').open() as source:
            self.x=json.loads(next(source))['samples'][0]

    def test_status(self):
        r=status(self.request)
        self.assertEqual(r['end'],round(r['entered']+r['read']+r['handler']+r['reply'],8))
        for key,value in [('connected',125),('sql',28),('client_wait',-1),('end',141)]:
            with self.assertRaises(ValueError):
                status(dict(self.request,**{key:value}))

    def test_nested_sync(self):
        wall=self.x['admission']['stages']['commit'][0]
        self.assertEqual(commit(self.x,[100,wall,50,70,1,0])['outside'],0)
        for v in [[0,wall,20,1,1,0],[0,wall,20,0,1,1],[0,0,0,0,0,0],[0,1,-1,0,1,0]]:
            with self.assertRaises(ValueError):
                commit(self.x,v)

    def test_readiness_excluded(self):
        row=dict(readiness=[dict(self.request,end=5000000)]*2,requests=[self.request]*100,
                 samples=[self.x]*100,commits=[[0,1,1,0,1,0]]*100)
        row['requests'][10]=dict(self.request,end=3000000,client_wait=1800000)
        row['requests'][11]=dict(self.request,end=2200000)
        r=describe([row])
        self.assertEqual((r['early']['slow'],r['late']['slow'],r['all']['wait_half']),(1,1,1))
        self.assertEqual(r['all']['worst_position'],11)
        for key in row:
            with self.assertRaises(ValueError):
                describe([dict(row,**{key:row[key][:-1]})])


if __name__=='__main__':
    unittest.main()
