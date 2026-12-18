import unittest
from setups import Bar
from trend_review import setup,close,net,STEP
from trend_check import blend,cut
from trend_risk import risk

class TrendTests(unittest.TestCase):
    def test_closed_only(self):
        a=[Bar(i*STEP,100,101,99,100,1) for i in range(201)]
        a[199]=Bar(199*STEP,100,104,100,103,2)
        signal=setup(a,200,55,'trend')
        self.assertEqual(signal[0],1)
        a[200]=a[200]._replace(h=2000,l=1)
        self.assertEqual(signal,setup(a,200,55,'trend'))
        a[199]=a[199]._replace(v=0)
        self.assertIsNone(setup(a,200,55,'trend'))

    def test_gap_and_ambiguity(self):
        a=[Bar(0,100,101,99,100,1),Bar(STEP,94,105,93,104,1)]
        self.assertEqual(close(a,0,2,1,2,'fixed')[1],94)
        a[1]=a[1]._replace(o=100)
        self.assertEqual(close(a,0,2,1,2,'fixed')[1],98)
        self.assertEqual(close(a,0,2,-1,2,'fixed')[1],102)

    def test_trailing_level_effective_next_bar(self):
        a=[Bar(i*STEP,100,102,99,101,1) for i in range(11)]
        a[10]=a[10]._replace(l=97)
        self.assertEqual(close(a,0,11,1,5,'channel'),(10,99,5,'stop'))
        a[10]=a[10]._replace(h=103,l=100)
        self.assertEqual(close(a,0,11,-1,5,'channel'),(10,102,5,'stop'))

    def test_bookkeeping(self):
        x=dict(gross=.01,turnover=.2,fund=1,exit=1)
        self.assertAlmostEqual(net(x),.00966)
        self.assertAlmostEqual(blend([x],[])[0],.483)
        self.assertEqual(cut([[x],[]]),[[],[]])
        self.assertEqual(risk([1,1.2,1.08])[1],10)

if __name__=='__main__':unittest.main()
