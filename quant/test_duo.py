import unittest
import numpy as np
from setups import Bar
from duo_rules import kim,bul,ema,frames
from duo_replay import settle,MIN
from duo_swing import exit_trade
from duo_final import failure

class DuoTests(unittest.TestCase):
    def test_prefix(self):
        rng=np.random.default_rng(42)
        c=np.cumsum(rng.normal(0,.3,1600))+100
        a=[Bar(i*MIN,x-.1,x+.25,x-.25,x,float(rng.integers(20,300))) for i,x in enumerate(c)]
        for engine in (kim,bul):
            early=list(engine(frames(a[:1200],1)))
            self.assertTrue(early)
            self.assertEqual(early,[s for s in engine(frames(a,1)) if s[0]<1200])
        self.assertEqual(list(failure(a[:1200])),[s for s in failure(a) if s[0]<1200])

    def test_ema(self):
        self.assertAlmostEqual(ema(np.array([1.,3.,5.]),3)[-1],3.5)

    def test_gap_both_sides(self):
        for d in (-1,1):
            a=[Bar(0,100,101,99,100,10),Bar(MIN,100-4*d,107,93,100,10)]
            r=settle(a,0,2,d,100-2*d,100+5*d,'K_triangle',1,True)
            self.assertEqual(r[3],'gap')
            self.assertAlmostEqual(r[1],1-.04*d)
            a[1]=a[1]._replace(o=100)
            self.assertEqual(settle(a,0,2,d,100-2*d,100+5*d,'B_cross',1,True)[3:],
                             ('stop',0))

    def test_partial(self):
        a=[Bar(0,100,102,99,101,10),Bar(MIN,101,101,97,98,10)]
        r=settle(a,0,2,1,98,104,'B_cross',1,True)
        self.assertEqual(r[3:],('stop',1))
        self.assertAlmostEqual(r[1],1.004)

    def test_no_same_bar_exit_on_slow_signal(self):
        a=[Bar(i*MIN,100,100.1,99.9,100,1) for i in range(3)]
        a[2]=a[2]._replace(o=101,h=101)
        r=settle(a,0,3,1,98,104,'B_pull',1,True)
        self.assertEqual(r[0],2*MIN)
        self.assertEqual(r[3],'slow')
        self.assertEqual(r[1],1.01)

    def test_swing_trail(self):
        a=[Bar(i*MIN,100,101,99,100,1) for i in range(7)]
        a[5]=Bar(5*MIN,100,105,99,104,1)
        a[6]=Bar(6*MIN,102,103,98,99,1)
        r=exit_trade(a,5,7,1,97,105,'B_pull','half')
        self.assertEqual(r[0],6*MIN)
        self.assertEqual(r[1],102)
        self.assertTrue(r[-1])
if __name__=='__main__':unittest.main()
