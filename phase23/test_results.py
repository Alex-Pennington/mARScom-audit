import unittest
from verify import compare, ORDER


def batches():
    counts = dict(shared=0,split=0)
    for v in ORDER*3:
        key = 'shared' if v=='prior' else 'split'
        counts[key]+=1
        yield dict(variant=key,progress=[[n,n] for n in range(1,5)],syncs=[3,3],
                   binaries=['01'*32,'02'*32],throttles=0,status=[.4]*94+[4]*6,
                   delivery={s:[x]*100 for s,x in [('enqueue',1),('inbox',2),('frame_ack',3)]},
                   samples=[dict(batch=counts[key],trial=1+j//4,mode='ACP127-'+'ZOPR'[j%4],
                                 enqueue=1000,inbox=2000,frame_ack=3000,post=1200,wake=1600,enter=1700,
                                 seen=2100,commit=2200,locks=30,chunks=6,wake_wait=300,rx_wait=15)
                            for j in range(100)])


class Outcomes(unittest.TestCase):
    def test_ranks(self):
        split = compare(list(batches()))['split']
        self.assertEqual(split['release']['status_p95_ms']['passed'],0)
        self.assertEqual(split['release']['status_median_ms']['passed'],6)
        self.assertEqual(split['diagnostic']['p95_ms']['handoff'],.4)

    def test_invalid(self):
        for change in [dict(variant='split'),dict(syncs=[1,3]),dict(status=[1]),
                       dict(binaries=['00'*32]*2),dict(progress=[[1,1]]*4)]:
            rows = list(batches())
            rows[0].update(change)
            with self.assertRaises(ValueError):
                compare(rows)
        for change in [dict(wake=1100),dict(locks=700),dict(mode='ACP127-O'),dict(chunks=0)]:
            rows = list(batches())
            rows[0]['samples'][0].update(change)
            with self.assertRaises(ValueError):
                compare(rows)


if __name__=='__main__':
    unittest.main()
