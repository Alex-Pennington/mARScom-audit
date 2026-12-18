import unittest
from verify import admission,STAGES
from phase25.verify import validate


def sample():
    spans={k:[0,0,0,0] for k in STAGES if k not in ('schema','purge','receipts')}
    spans['other_exec']=[0,0,0,0]
    for k in ('dispatch','begin','commit','prepare','step','cleanup','mutex'):
        spans[k]=[1000000,200000,1,1]
    return dict(admission=dict(start=0,connected=10,entered=9,ready=20,done=7020,end=7030,
                               worker_wait=4,client_wait=7,stages=spans),enqueue=7050)


class Audit(unittest.TestCase):
    def test_split(self):
        v=admission(sample())
        self.assertEqual((v['commit'],v['commit_cpu'],v['sql'],v['elapsed']),(1,.2,3,7.03))

    def test_broken_transaction(self):
        for k in ('begin','commit','mutex','prepare','cleanup'):
            x=sample()
            x['admission']['stages'][k][-1]=0
            with self.assertRaises(ValueError):
                admission(x)
        for k in ('connected','ready','done','end'):
            x=sample()
            x['admission'][k]=9000
            with self.assertRaises(ValueError):
                admission(x)

    def test_reject_poll_schema_work(self):
        stages={k:[0,0,0,0] for k in STAGES}
        for k in ('dispatch','view','message','extras','finish','mutex','open_db','prepare','step','cleanup'):
            stages[k]=[1000,900,0,1]
        p=dict(side='sender',ready=1,done=11,stages=stages)
        validate(p,True,True)
        for k in ('schema','purge','receipts','index_check'):
            with self.assertRaises(ValueError):
                validate(dict(p,done=12,stages={**stages,k:[1000,900,0,1]}),True,True)


if __name__=='__main__':
    unittest.main()
