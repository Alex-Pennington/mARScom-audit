from copy import deepcopy
import unittest
from verify import diagnostics,history,here,lines,analyze
from phase34.policy import replacement,resolve


class Loaded(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=lines(here/'evidence/local.jsonl')

    def test_history(self):
        old=history()
        self.assertEqual(sum(sum(r.values()) for r in old['current'].values()),37)

    def test_replacements(self):
        for layout in ('idle','reserve','compact-idle'):
            self.assertEqual(resolve(layout,{'compact'}),'compact')
        for layout in ('split','dual3-idle'):
            self.assertEqual(resolve(layout,{'dual3'}),'dual3')
        for name in replacement:
            with self.assertRaises(ValueError):
                resolve(name,set())

    def test_separate_binaries(self):
        rows=deepcopy(self.rows)
        rows[0]['probe']['binary']=rows[0]['binary']
        with self.assertRaisesRegex(ValueError,'probe identity'):
            analyze(rows)

    def test_progress_and_order(self):
        for field,value in [('delta',[1,0]),('cpus',[]),('client',[]),('priority',[])]:
            with self.subTest(field=field):
                row=deepcopy(self.rows[0])
                row['probe'][field]=value
                with self.assertRaises(ValueError):
                    diagnostics([row])
        row=deepcopy(self.rows[0])
        row['probe']['priority'][0]['trial']=2
        with self.assertRaisesRegex(ValueError,'probe order'):
            diagnostics([row])

    def test_commit_bounds(self):
        row=deepcopy(self.rows[0])
        row['probe']['priority'][0]['tx']['enqueue']['wal']=10**12
        with self.assertRaisesRegex(ValueError,'sync coverage'):
            diagnostics([row])

    def test_priority_gate_is_independent(self):
        rows=deepcopy(self.rows)
        for stage,series in rows[0]['delivery'].items():
            series[2]=series[6]=100
        results,details=analyze(rows)
        self.assertLess(results['idle']['release']['priority_P_enqueue']['passed'],8)
        misses=[x for x in details['idle']['failures'] if x['batch']==1
                and x['metric']=='priority_P_enqueue']
        self.assertEqual(misses[0]['value'],100)


if __name__=='__main__':
    unittest.main()
