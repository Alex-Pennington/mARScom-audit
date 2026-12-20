import unittest
from block import activity, overlap
from review import counters, stats


def event(t, op, sector=42):
    suffix = 'worker' if op=='issue' else '0'
    return f'task [001] 2.{t:09}: block_rq_{op}: 8,0 WS 4096 () {sector} + 8 [{suffix}]'


class Trace(unittest.TestCase):
    def test_concurrent_same_sector(self):
        stream = [event(1,'issue'),event(3,'issue'),event(5,'complete'),event(7,'complete')]
        self.assertEqual(activity(stream,'8,0'), [(2000000001,2000000007)])

    def test_clip(self):
        self.assertEqual(overlap([(1,4),(5,9),(11,15)],[4,9,15],3,12),6)
        self.assertEqual(overlap([(1,4)],[4],4,9),0)

    def test_reject(self):
        a,b = event(1,'issue'),event(2,'complete')
        for rows in ([],[a],[b],[a,'LOST EVENTS',b],[a,event(2,'requeue'),b],
                     [a,event(2,'complete',43)],[a,b.replace('[0]','[1]')],
                     [a,event(0,'complete')],[a,'bad block_rq_issue:',b]):
            with self.subTest(rows=rows),self.assertRaises(ValueError):
                activity(rows,'8,0')

    def test_counters(self):
        self.assertEqual(counters([1,0,1,1,1,1,2,3,4,5]),(1,0,[1,2,3,4]))
        with self.assertRaises(ValueError):
            counters([1,0,2,1,0,0,1,2,3,4])

    def test_rank(self):
        self.assertEqual(stats(range(1,101))['p95'],95)


if __name__=='__main__':
    unittest.main()
