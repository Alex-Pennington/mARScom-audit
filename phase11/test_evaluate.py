import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from evaluate import compare_gaps, samples, positive


class Check(unittest.TestCase):
    def test_samples(self):
        with TemporaryDirectory() as d:
            path = Path(d)/'rows'
            first = ['a',1,3]
            second = ['a',2,5]
            for bad in ([first], [second,first], [first,first], [first,second,['b',1,7]]):
                path.write_text('\n'.join(map(json.dumps,bad)))
                with self.assertRaises(ValueError):
                    samples(path,['a'],2)
            path.write_text('\n'.join(map(json.dumps,[first,second])))
            self.assertEqual(samples(path,['a'],2),{'a':4})

    def test_not_durations(self):
        for v in [None, True, 0, -1, float('nan'),float('inf')]:
            with self.assertRaises(ValueError):
                positive(v)

    def test_gaps(self):
        before = [dict(table='modules',entry=str(n),operations=1,ms=4,probe='test')
                  for n in range(60)]
        after = [dict(r) for r in before]
        after[0]['ms'] = 6
        after[1]['ms'] = 6.01
        after[2]['probe'] = 'changed'
        decisions = compare_gaps(after,before)
        self.assertEqual([r['decision'] for r in decisions[:3]],['pass','review','changed context'])
        after[3]['operations'] = 2
        with self.assertRaises(ValueError):
            compare_gaps(after,before)
        with self.assertRaises(ValueError):
            compare_gaps(before[:-1]+[before[0]],before)


if __name__=='__main__':
    unittest.main()
