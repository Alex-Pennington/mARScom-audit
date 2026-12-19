import unittest
from collections import Counter
from verify import validate,rate,order,original


def record():
    return dict(variant='compact-idle',cpus=[0],throttles=0,
                status=[1]*100,delivery={k:[1]*100 for k in ('enqueue','inbox','frame_ack')},
                times=[2000000000,2500000000,3000000000],quiet=1000000000,
                progress=[[1,1],[2,2],[3,3]],writers=[
                    dict(cpu=1,policy=5,nice=0,cycles=[[t,16,1000] for t in
                         (1000000000,2100000000,3000000000)]) for _ in range(2)])


class Throughput(unittest.TestCase):
    def test_budget(self):
        from qualify import decisions
        group=dict(release=dict(inbox=dict(passed=8,values=[1]*8)),active=dict(cycles_s=80,cpu_MiB_s=100))
        self.assertEqual(decisions(group,80,100),[])
        self.assertEqual(decisions(group,81,101),["cycles_s","cpu_MiB_s"])
        group["release"]["inbox"]["passed"]=7
        self.assertEqual(decisions(group),["inbox"])

    def test_prior(self):
        self.assertEqual(sum(map(len,original().values())),21)

    def test_balance(self):
        blocks=[order[i:i+4] for i in range(0,len(order),4)]
        self.assertEqual(len(blocks),8)
        for i in range(4):
            self.assertEqual(sorted(Counter(block[i] for block in blocks).values()),[2]*4)
        self.assertEqual(sorted(Counter((a,b) for block in blocks for a,b in zip(block,block[1:])).values()),[2]*12)

    def test_rate(self):
        b=record()
        validate(b)
        self.assertEqual(rate(b)['syncs_s'],4)
        self.assertEqual(rate(b)['iterations_s'],64)
        self.assertEqual(rate(b,True)['syncs_s'],2)

    def test_bad_input(self):
        for bad in (dict(cpus=[0,1]),dict(status=[]),dict(progress=[[1,1]]*3),
                    dict(times=[1,1,1]),dict(writers=[])):
            with self.assertRaises(ValueError):
                validate(dict(record(),**bad))
        for bad in (dict(policy=0),dict(cpu=0),dict(cycles=[[10,1,1],[5,2,1]])):
            b=record()
            b['writers'][0].update(bad)
            with self.assertRaises(ValueError):
                validate(b)


if __name__=='__main__':
    unittest.main()
