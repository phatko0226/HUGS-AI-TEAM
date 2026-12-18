import unittest
from setups import Signal,Bar
from half_review import half_exit,MIN

class TestHalf(unittest.TestCase):
    def test_paths(self):
        for d in [1,-1]:
            s=Signal("test",d,0,100-d,100+5*d,100)
            def bar(i,hi,lo):
                a,b=100+d*hi,100+d*lo
                return Bar(i*MIN,100,max(a,b),min(a,b),100,1)
            def sim(*bars):
                return half_exit(s,100,bars,False,{MIN:.001})
            _,ratio,carry,reason,scaled=sim(bar(0,4,0),bar(1,0,-2))
            self.assertAlmostEqual(ratio,1+d*.01)
            self.assertAlmostEqual(carry,d*.0005)
            self.assertEqual((reason,scaled),('stop',1))
            self.assertEqual(sim(bar(0,5,-2))[3:],('stop',0))
            self.assertAlmostEqual(sim(bar(0,6,0))[1],1+d*.04)
            self.assertAlmostEqual(sim(bar(0,3,0))[1],1+d*.015)
