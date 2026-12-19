import unittest
from verify import partition,order
from collections import Counter


class Locks(unittest.TestCase):
    def test_accounting(self):
        old=[[i,10,5,2,1,1] for i in range(1,7)]
        self.assertEqual(partition(old,60,54,True),
                         dict(wait=60,tx_done=30,tick=12,message_view=6,other=6,
                              unattributed=6,through_lock=64))
        self.assertEqual(partition(old[-1:],10,4,False)['through_lock'],14)

    def test_bad_counts(self):
        for row in ([5,10,5,2,1,1],[6,10,7,2,1,1],[6,11,1,0,0,0],[6,10,-1,0,0,0]):
            with self.assertRaises(ValueError):
                partition([row],10,4,False)
        with self.assertRaises(ValueError):
            partition([[6,10,1,0,0,0]],10,4,True)

    def test_crossover(self):
        seq=order()
        self.assertEqual(Counter(seq),dict(shared=6,split=6,batch=6,idle=6))
        for i in range(6):
            block=seq[4*i:4*i+4]
            self.assertEqual(block.index('shared')-block.index('idle'),(-1)**i)


    def test_compact(self):
        from verify import compact,sequence
        rows=[dict(variant=v,binaries=['af'*32]*2,throttles=0,cpus=[0] if v=='compact' else [0,1],
                   progress=[[1,1],[2,2],[3,3]],syncs=[2,2],status=[.4]*100,
                   delivery={k:[1.]*100 for k in ('enqueue','inbox','frame_ack')}) for v in sequence]
        self.assertEqual(compact(rows)['compact']['release']['status_p95_ms']['passed'],6)
        for field,bad in [('cpus',[0,1]),('syncs',[2,1]),('progress',[[1,1],[2,1],[3,3]]),
                          ('status',[.3]*99),('variant','shared')]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                compact([rows[0],dict(rows[1],**{field:bad}),*rows[2:]])


if __name__=='__main__':
    unittest.main()
