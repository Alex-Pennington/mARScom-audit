"""Use synthetic device IDs only for parser tests, never for host qualification."""
from pathlib import Path
import unittest
from compare49 import compare, ranks
from storage49 import audit, lines, plan, report, validate, distinct, ledger

pair = dict(dev=10,disk='8:0',fs='ext4')
other = dict(dev=11,disk='8:16',fs='xfs')
devices = dict(pair=pair,writer=other)


class Placement(unittest.TestCase):
    def test_disk(self):
        distinct(pair,other)
        for bad in (pair,dict(other,disk='8:0'),dict(other,disk=None),
                    dict(other,fs='overlay'),dict(other,fs='tmpfs')):
            with self.assertRaises(ValueError):
                distinct(pair,bad)

    def test_release(self):
        rows = [dict(pair_device=10,writer_devices=[11,11]) for _ in range(64)]
        validate(rows,devices)
        for bad in (dict(pair_device=11),dict(writer_devices=[10,11]),
                    dict(writer_io='idle'),dict(writer_devices=[11])):
            with self.assertRaises(ValueError):
                validate(rows[:-1]+[dict(rows[-1],**bad)],devices)
        with self.assertRaises(ValueError):
            validate(rows[:-1],devices)

    def test_ranked_gap_rejected(self):
        row = lines(audit/'phase48/evidence/vm/trace.jsonl')[0]
        j = sorted((row['delivery']['enqueue'][i],i) for i in range(1,100,4))[23][1]
        end = row['endpoints']['enqueue'][j]
        begin = end-round(row['delivery']['enqueue'][j]*1e6)
        for event in row['sync48']:
            if begin<=event[1]<end and event[0]=='AW' and event[5]=='I':
                event[5]='X'
        with self.assertRaisesRegex(ValueError,'missing commit'):
            ranks(row)
        with self.assertRaisesRegex(ValueError,'incomplete ranked'):
            ranks(row,[])

    def test_crossover(self):
        rows = lines(audit/'phase48/evidence/vm/trace.jsonl')
        for b,(_,split) in zip(rows,plan*4):
            b.pop('writer_io',None)
            b.update(pair_device=10,writer_devices=[11 if split else 10]*2)
        validate(rows,devices,True)
        arms = report(rows,storage=True)
        self.assertEqual([arms[a]['messages'] for a in ('same','split')],[3200,3200])
        self.assertEqual(len(ledger(arms)),29)
        metrics = compare(rows)
        for name in arms:
            self.assertEqual(sum(v["ms"][name+"_over_limit"] for v in metrics.values()),
                             len(arms[name]["delivery_misses"]))
        rows[0]['writer_devices'] = rows[1]['writer_devices']
        with self.assertRaises(ValueError):
            validate(rows,devices,True)


if __name__ == '__main__':
    unittest.main()
