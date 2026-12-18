from datetime import date
import unittest
from unittest.mock import patch
from setups import Bar
from day_lab.sessions import hours,H,M
from .broker import execute
from .study import Learner
from .observe import settle
from .signals import produce

class Intraday(unittest.TestCase):
    def setUp(self):
        self.start,self.end=hours(date(2026,11,27))
        self.a=[Bar(self.start+(i-210)*M,100,100.2,99.8,100,10) for i in range(420)]
        self.x=dict(t=self.start+20*M,id='test',i=230,s='BTC',name='T_break',
                    d=1,p=100,sl=99,tp=102,weekend=False)
    def trade(self,**kw):
        return execute(self.x,self.a,self.end,None,**kw)
    def test_two_sides(self):
        self.a[231]=self.a[231]._replace(l=97,h=103)
        for d in (1,-1):
            self.x.update(d=d,sl=100-d,tp=100+2*d)
            r=self.trade(mode='fixed')
            self.assertEqual('stop',r['reason'])
            self.assertLess(r['net'],0)
            self.assertIsNone(r['partial'])
    def test_exit_before_close(self):
        self.assertEqual(self.trade()['exit'],self.end-5*M)
        self.x['i']=400
        self.assertEqual(self.trade(),'cutoff')
    def test_gear(self):
        low=self.trade(leverage=3)
        high=self.trade(leverage=5)
        self.assertEqual(low['net'],high['net'])
        self.assertLess(high['margin'],low['margin'])
        self.assertGreater(high['liq_proxy'],low['liq_proxy'])
    def test_half(self):
        self.a[232]=self.a[232]._replace(h=101.2,c=101)
        self.a[233]=self.a[233]._replace(o=101,h=101.2)
        r=self.trade()
        self.assertAlmostEqual(r['partial']['qty'],r['qty']/2)
        self.assertEqual(r['exit'],self.a[233].t)
        self.assertAlmostEqual(r['net'],r['gross']-r['execution_cost'])
    def test_missing_or_expensive(self):
        self.a[231]=self.a[231]._replace(v=0)
        self.assertEqual(self.trade(),'missed')
        self.a[231]=self.a[231]._replace(v=1,o=105,h=106)
        self.assertEqual(self.trade(),'missed')
    def test_learning_cut(self):
        m=Learner()
        m.rows=[(self.start,[1],2)]*60
        self.assertIsNone(m.fit(self.start))
        self.assertGreater(m.fit(self.start+M)[0],0)
    def test_prefix(self):
        h={'BTC':{self.start//H*H-i*H:100 for i in range(-5,30)}}
        self.a[239]=self.a[239]._replace(c=101,h=101,v=40)
        early=produce({'BTC':self.a[:240]},self.start,self.start+30*M,h,{},False)
        later=produce({'BTC':self.a},self.start,self.end,h,{},False)
        self.assertTrue(early)
        self.assertEqual(early,[x for x in later if x['i']<=240])
    def test_restart(self):
        st=dict(pending=dict(x=self.x,span=(self.start,self.end),room=.008),
                cash=1.,locks={},count=0,stops=0)
        def bars(s,a,b,unit):
            return [[x.t,x.o,x.h,x.l,x.c,x.v,0,0,'1'] for x in self.a if a<=x.t<b]
        with patch('intraday.observe.prices',bars):
            settle(st,self.start+25*M)
            self.assertTrue(st['mark']['open'])
            settle(st,self.end)
            settle(st,self.end)
            self.assertEqual(st['count'],1)
            self.assertIsNone(st['pending'])
