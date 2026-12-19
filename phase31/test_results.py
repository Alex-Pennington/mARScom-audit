import unittest
from collections import Counter
from verify import order,followup,validate,exceptions,original,status,gates


class Crossover(unittest.TestCase):
    def test_rotation(self):
        self.assertEqual(followup,['compact-idle' if k=='reserve' else k for k in order])
        self.assertEqual(len(order),18)
        for position in range(3):
            self.assertEqual(Counter(order[position::3]),dict(idle=2,compact=2,reserve=2))
        self.assertEqual(len(set(zip(*[iter(order)]*3))),6)

    def test_reconstruction(self):
        cases=original()
        self.assertEqual(sum(len(x['cases']) for x in cases if x['policy']=='idle'),58)
        self.assertEqual([(x['batch'],x['metric']) for x in cases[6:]],
                         [(2,'inbox'),(5,'inbox'),(5,'frame_ack')])

    def test_failed_batch_requires_two_slow_priority_trials(self):
        b=dict(variant='reserve',status=[status]*100,delivery={k:[v]*100 for k,v in gates.items()})
        b['delivery']['inbox'][0]+=1
        b['delivery']['inbox'][1]+=1
        self.assertFalse(exceptions([b]))
        b['delivery']['inbox'][5]+=1
        self.assertEqual([c['trial'] for c in exceptions([b])[0]['cases']],[1,2])

    def test_affinity_and_wait(self):
        b=dict(variant='reserve',cpus=[0,1],client=[[100,99]]*100)
        validate(b)
        validate(dict(b,variant="compact-idle",cpus=[0]))
        for changes in (dict(cpus=[0]),dict(variant='compact'),dict(client=[]),dict(client=[[1,2]]*100)):
            with self.assertRaises(ValueError):
                validate(dict(b,**changes))


if __name__=='__main__':
    unittest.main()
