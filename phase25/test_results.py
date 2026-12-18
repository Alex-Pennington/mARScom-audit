import unittest
from verify import validate,summarize,STAGES


def poll():
    s={k:[1000000,800000,0,1] for k in STAGES}
    s['arrival']=[0,0,0,0]
    return dict(side='sender',ready=500,done=14500,stages=s)


class Accounting(unittest.TestCase):
    def test_exclusive(self):
        p=poll()
        validate(p,True)
        r=summarize([({'batch':1},p),({'batch':1},p)])
        self.assertEqual(r['p95_ms']['handler'],14)
        self.assertEqual(r['p95_ms']['sqlite'],8)
        self.assertEqual(r['p95_ms']['sqlite_off_cpu'],1.6)
        self.assertEqual(r['p95_ms']['response'],3)
        self.assertEqual(r['slow_leaders'],{'sqlite':2})
        self.assertEqual(r['first_ddl_ms'],[4])
        self.assertEqual(r['later_ddl_max_ms'],4)

    def test_broken_spans(self):
        for key in STAGES:
            p=poll()
            del p['stages'][key]
            with self.assertRaises(ValueError):
                validate(p,True)
        for key,b in [('schema',[1000000,0,0,0]),('mutex',[1000000,0,-1,1]),
                      ('arrival',[1000000,0,0,1]),('finish',[0,0,0,0])]:
            p=poll()
            p['stages'][key]=b
            with self.assertRaises(ValueError):
                validate(p,True)
        with self.assertRaises(ValueError):
            validate(dict(poll(),done=20000),True)

    def test_receiver_retry(self):
        p=poll()
        p['side']='receiver'
        for k in ['extras','finish','schema','purge','receipts','index_check','open_db']:
            p['stages'][k]=[0,0,0,0]
        p['stages']['arrival']=[7000000,1000,1,1]
        validate(p,False)
        with self.assertRaises(ValueError):
            validate(p,True)


if __name__=='__main__':
    unittest.main()
