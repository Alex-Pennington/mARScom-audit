import unittest

from report import analyze
from storage import distinct, parse, timing


class Storage(unittest.TestCase):
    def setUp(self):
        self.first = dict(dev=1,disk='8:0',fs='ext4')
        self.second = dict(dev=2,disk='8:16',fs='xfs')

    def test_aliases_and_unverified_disks(self):
        for key,value in [('dev',1),('disk','8:0'),('disk',None),('fs','tmpfs'),('fs','overlay')]:
            with self.assertRaises(ValueError):
                distinct(self.first,dict(self.second,**{key:value}))

    def test_misplaced_wal(self):
        with self.assertRaisesRegex(ValueError, 'invalid WAL'):
            parse('WAL17 B 2 5 10 1', 1)

    def test_crossover_and_gates(self):
        batch = {s:[i+1]*100 for i,s in enumerate(timing.STAGES)}
        order = ['cpu','same','separate','separate','same','cpu']
        rows = [dict(condition=c,cycles=1,batches=[batch]*3) for c in order]
        rows += [dict(condition=c,cycles=1,writer=[] if c=='cpu' else [[1,1]],trials=[[i*5,1,2,3,0] for i in range(100)],
                      wal=[['A',1,2,0],['B',1,2,1]]) for c in order]
        data = dict(volumes=[self.first,self.second], binary='aa'*32, rows=rows)
        self.assertEqual(sum(analyze(data)['separate']['passed'].values()),18)
        batch['frame_ack'][1] = batch['frame_ack'][5] = 30
        self.assertEqual(analyze(data)['same']['passed']['frame_ack'],0)
        rows[-1]['cycles'] = 0
        with self.assertRaisesRegex(ValueError,'stalled'):
            analyze(data)
        rows.pop()
        with self.assertRaisesRegex(ValueError,'reordered'):
            analyze(data)

    def test_no_silent_downgrade(self):
        with self.assertRaisesRegex(ValueError,'number of volumes'):
            analyze(dict(volumes=[self.first]))


if __name__=='__main__':
    unittest.main()
