import unittest
from chart_review import turn,resolve,MIN
from setups import Bar

class ChartTests(unittest.TestCase):
    def setUp(self):
        self.bars=[Bar(i*MIN,100,101,99,100,1) for i in range(25)]
        self.bars[-1]=Bar(24*MIN,100,101,96,100.5,1)

    def test_mirrors(self):
        for d in (1,-1):
            seq=self.bars if d==1 else [Bar(b.t,200-b.o,200-b.l,200-b.h,200-b.c,b.v) for b in self.bars]
            s,=turn(seq,25*MIN,60)
            self.assertEqual((s.side,s.stop),(d,100-4*d))
            self.assertGreater((s.target-s.stop)*d,0)
            self.assertEqual(resolve(s,100,[Bar(0,100,109,91,100,1)],False,{})[3],"stop")
            self.assertEqual(resolve(s,100,[Bar(0,100,109,91,100,0)],False,{})[3],"stale_mark")

    def test_retest(self):
        self.assertFalse(turn(self.bars,25*MIN,5))
        self.bars[-8]=self.bars[-8]._replace(l=96)
        self.assertEqual(turn(self.bars,25*MIN,5)[0].stop,96)
        self.bars[-1]=self.bars[-1]._replace(v=0)
        self.assertFalse(turn(self.bars,25*MIN,5))
        self.assertFalse(turn(self.bars,25*MIN,60))
