import unittest
from copy import deepcopy
from verify import here,lines,score


class Confirmation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=lines(here/'evidence/local.jsonl')

    def test_incomplete(self):
        with self.assertRaisesRegex(ValueError,'complete'):
            score('local',self.rows[:32])

    def test_diagnostic(self):
        for extra in ('endpoints','writer_io'):
            rows=deepcopy(self.rows)
            rows[1][extra]=None
            with self.assertRaisesRegex(ValueError,'diagnostic batch'):
                score('local',rows)

    def test_repeated(self):
        with self.assertRaisesRegex(ValueError,'order'):
            score('local',self.rows[:32]*2)

    def test_wrong_release(self):
        with self.assertRaisesRegex(ValueError,'mismatch'):
            score('local',self.rows,'0'*64)

    def test_splicing(self):
        for key in ('session','position','mode','trial','hz','start_ns','steal'):
            rows=deepcopy(self.rows)
            rows[-1]['probe'][key]=[-1,1] if key=='steal' else 0
            with self.subTest(field=key),self.assertRaises(ValueError):
                score('local',rows)

    def test_individual_gate(self):
        rows=deepcopy(self.rows)
        for r in rows:
            r['status']=[0.5]*100
        rows[-1]['status'][-1]=2.0
        result=score('local',rows)
        self.assertEqual([t['individual_misses'] for t in result['trials']],[0,1])
        self.assertFalse(result['passed'])


if __name__=='__main__':
    unittest.main()
