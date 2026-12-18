import unittest
from setups import Bar,Signal
from screen_signals import levels,candidates,squeeze,MIN
from screen_hour import rejection_exit
from screen_replay import signals,resolve,DEV,TEST,utc
from screen_extra import START,END,YEAR

def mirror(b):
    return Bar(b.t,200-b.o,200-b.l,200-b.h,200-b.c,b.v)

class ChartTests(unittest.TestCase):
    def setUp(self):
        self.a=[Bar(i*MIN,100,101,99,100,10) for i in range(200)]

    def test_averages(self):
        self.a[-1]=Bar(199*MIN,100,108,100,107,20)
        self.assertEqual(levels(self.a)[:2],(101,100.28))
        self.assertAlmostEqual(levels(self.a)[-1],100+14/101)
        with self.assertRaises(ValueError):levels(self.a[1:])

    def test_flush_and_no_future(self):
        a=self.a
        a[-2:]=[Bar(198*MIN,100,100,94,95,30),Bar(199*MIN,95,100,95,99.5,10)]
        a.append(Bar(200*MIN,100,102,99,100,1))
        for z,d in [(a,1),([mirror(b) for b in a],-1)]:
            r=list(signals(z,200))
            self.assertEqual((r[0].name,r[0].side),('flush',d))
            self.assertEqual(r,list(signals(z[:-1]+[z[-1]._replace(c=500,h=500)],200)))
            z[-2]=z[-2]._replace(v=0)
            self.assertFalse(list(signals(z,200)))

    def test_squeeze(self):
        for i in range(193,199):
            self.a[i]=self.a[i]._replace(h=100.5,l=99.5)
        self.a[-1]=Bar(199*MIN,100,101,100,100.8,21)
        for a,d in [(self.a,1),([mirror(x) for x in self.a],-1)]:
            s,=squeeze(a,200*MIN)
            self.assertEqual(s.side,d)
            self.assertGreater(d*(s.target-a[-1].c),0)
            self.assertGreater(d*(a[-1].c-s.stop),0)
        with self.assertRaises(ValueError):list(candidates(self.a,199*MIN))

    def test_ambiguous_and_gap(self):
        s=Signal('test',1,0,99,103,102)
        p=[Bar(0,100,104,98,101,10)]
        self.assertEqual(resolve(s,100,p,True,{})[1:],(.99,0,'stop',0))
        p=[Bar(0,100,102,100,101,1),Bar(MIN,98,104,97,103,10)]
        self.assertEqual(rejection_exit(s,100,p,{})[1:],(.98,0,'stop',0))
        p[1]=p[1]._replace(o=101)
        self.assertEqual(rejection_exit(s,100,p,{})[1:],(1.01,0,'reject',0))

    def test_windows(self):
        windows=sorted([(utc(a),utc(b)) for (a,b),_ in DEV+TEST]+[(START,END),YEAR])
        self.assertTrue(all(a[1]<=b[0] for a,b in zip(windows,windows[1:])))

if __name__=='__main__':unittest.main()
