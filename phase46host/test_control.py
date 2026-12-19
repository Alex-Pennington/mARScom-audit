import unittest
from verify import sample


class Control(unittest.TestCase):
    def test_bounds(self):
        valid=dict(cpus=[2,3],ns=[1]*100,steal=[0,1],hz=100,bytes=1024)
        sample(valid)
        for field,bad in [('cpus',[0,1]),('ns',[1]*99),('ns',[-1]*100),('steal',[0,-1]),
                          ('hz',0),('bytes',65536)]:
            with self.subTest(field=field),self.assertRaises(ValueError):
                sample(dict(valid,**{field:bad}))


if __name__=='__main__':
    unittest.main()
