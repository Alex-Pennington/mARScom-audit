from copy import deepcopy
import json
import shutil
import tempfile
from pathlib import Path
import unittest
from qualify import qualify,load_run
from phase33.verify import history,order,names,matrix,lines,here,priority,prior
from phase33.confirmation import verify_inputs


class Confirmation(unittest.TestCase):
    def setUp(self):
        self.logs=[here/d/'local.jsonl' for d in ('evidence','confirmation')]
        self.replay=here/'confirmation/replay'
        self.digest=lines(self.logs[0])[0]['binary']

    def test_both_runs(self):
        runs,check=verify_inputs(self.logs,self.replay,self.digest)
        self.assertEqual(len(runs),2)
        self.assertLessEqual(check['p95'],check['limit'])

    def test_duplicate_and_foreign(self):
        with self.assertRaisesRegex(ValueError,'repeated batch'):
            verify_inputs(self.logs[:1]*2,self.replay,self.digest)
        with self.assertRaisesRegex(ValueError,'requires two'):
            verify_inputs(self.logs[:1],self.replay,self.digest)
        with self.assertRaisesRegex(ValueError,'release mismatch'):
            verify_inputs(self.logs,self.replay,'0'*64)

    def test_old_replay(self):
        with self.assertRaisesRegex(ValueError,'priority P replay review'):
            verify_inputs(self.logs,prior/'replay',self.digest)

    def test_damaged_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)/'copy'
            shutil.copytree(self.replay,folder)
            path=folder/'manifest.json'
            meta=json.loads(path.read_text())
            meta['samples']='0'*64
            path.write_text(json.dumps(meta))
            with self.assertRaisesRegex(ValueError,'damaged replay'):
                verify_inputs(self.logs,folder,self.digest)


class Results(unittest.TestCase):
    def test_balance(self):
        blocks=[order[i:i+8] for i in range(0,64,8)]
        for col in zip(*blocks):
            self.assertCountEqual(col,names)
        self.assertCountEqual([(a,b) for block in blocks for a,b in zip(block,block[1:])],
                              [(a,b) for a in names for b in names if a!=b])

    def test_legacy(self):
        self.assertEqual(sum(map(len,history()['reviews'].values())),47)

    def test_priority_order_and_rank(self):
        series=[1]*100
        row=dict(delivery=dict(enqueue=series))
        series[1]=series[5]=100
        series[2]=90
        self.assertEqual(priority([row])['passed'],1)
        series[6]=20
        self.assertEqual(priority([row])['worst'],20)
        self.assertEqual(priority([row])['passed'],0)

    def test_rotation_and_masks(self):
        rows=lines(here/'evidence/local.jsonl')
        matrix(rows)
        with self.assertRaises(ValueError):
            matrix(rows[:-1])
        next(b for b in rows if b['variant']=='dual3')['writers'][0]['cpu']=1
        with self.assertRaises(ValueError):
            matrix(rows)

    def test_reject_unrelated_binary(self):
        with self.assertRaisesRegex(ValueError,'appliance-core'):
            load_run(here/'evidence/local.jsonl',here/'test_results.py')

    def test_every_run_must_pass(self):
        first={k:dict(release={'priority_P_enqueue':dict(passed=8)},throttles=0,
                      active=dict(cycles_s=90,cpu_MiB_s=1200)) for k in names}
        other=deepcopy(first)
        self.assertEqual(set(qualify([first],3)),{'compact','split3','dual3'})
        other['compact']['release']['priority_P_enqueue']['passed']=7
        self.assertFalse(qualify([first,other],2))
        self.assertIn('compact-idle',qualify([first,other],2,idle=True))
        other['dual3']['throttles']=1
        self.assertNotIn('dual3',qualify([first,other]))
        self.assertFalse(qualify([first],min_sync=91))
        self.assertFalse(qualify([first],min_cpu=1201))
        with self.assertRaises(ValueError):
            qualify([first],min_cpu=float('nan'))


if __name__=='__main__':
    unittest.main()
