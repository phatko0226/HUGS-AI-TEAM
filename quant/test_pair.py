import unittest
from pair_validation import *

class PairTest(unittest.TestCase):
    def test_closed_box(self):
        from setups import Bar
        t=utc("2026-11-02")+15*H
        a=[Bar(t-i*5*MIN,100,104,96,100,25) for i in range(12,0,-1)]
        self.assertEqual(box(a),[])
        s=box(a+[Bar(t,98,99,95,98,25)])[0]
        self.assertEqual((s.side,s.level,s.target),(1,96,100))
        a+=[Bar(t,101,106,101,105,25),Bar(t+5*MIN,105,106,103,105,25)]
        self.assertEqual(box(a)[0].name,"box_break")
        self.assertEqual(box(a+[a[-1]._replace(t=t+10*MIN)]),[])
    def test_exit(self):
        from setups import Bar
        s=Signal("reaction",1,0,98,104,100)
        x=Bar(0,100,105,99,104,1)
        self.assertAlmostEqual(resolve(s,100,[x],True,{})[1],1.035)
        self.assertEqual(resolve(s,100,[x._replace(l=97)],True,{})[1],.98)
        path=[x._replace(h=102,c=102),Bar(MIN,102,103,100,101,1),Bar(2*MIN,100,110,90,95,1)]
        ex,ratio,carry,why,n=resolve(s,100,path,True,{MIN:.001,2*MIN:.001})
        self.assertEqual((ex,why,n),(2*MIN,'reversal',1))
        self.assertAlmostEqual(ratio,1.005)
        self.assertAlmostEqual(carry,.001515)
    def test_conflict_and_limit(self):
        row=dict(t=0,exit=0,symbol='BTC',risk=.01,side=1,ratio=.99,carry=0,reason='stop')
        self.assertFalse(simulate([row,row|dict(side=-1)])['n'])
        rows=[row|dict(t=i*MIN,exit=i*MIN) for i in range(60)]
        result=simulate(rows)
        self.assertGreater(result["worst"],-1)
        self.assertLess(result["n"],10)
        self.assertGreater(result["no_fee"],result["net"])
        self.assertLess(result["stress"],result["net"])
