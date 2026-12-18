import unittest
from multi_ai.test_engine import signal
from multi_ai.backtest import wallet,new_day,learn,H,START
from setups import Bar
from .policy import allowed,book_fill,recency,scale,advance,open_paper
from .observe import settle

class Lab(unittest.TestCase):
    def test_rolling_guard(self):
        row=dict(exit=START-H,sym='ETH',net=-.01,d=1,reason='stop')
        rows=[dict(row,exit=START-23*H),row]
        self.assertFalse(allowed(START,signal(),rows))
        self.assertTrue(allowed(START,signal(-1),rows))
        self.assertTrue(allowed(START+2*H,signal(),rows))
        self.assertTrue(allowed(START,signal(),[row,dict(row,net=.01)]))
        with self.assertRaises(ValueError):allowed(START,signal(),[dict(row,exit=START)])

    def test_pair_lock(self):
        r=dict(exit=START-H,sym='BTC',net=.01,d=-1,reason='target')
        self.assertFalse(allowed(START+7*H,signal(),[r]))
        self.assertTrue(allowed(START+8*H,signal(),[r]))

    def test_recency(self):
        r=dict(rule='B_cross',exit=START-H,net=.01,state='range')
        a=[dict(r,exit=START-H-365*24*H,net=-.01),r]
        m=learn(a,START)
        result=recency(a,START,m)
        self.assertGreater(result['table']['B_cross/range']['bp'],0)
        self.assertEqual(result,recency(a+[dict(r,exit=START)],START,m))

    def test_exposure_bounds(self):
        for d in (-1,1):
            x=dict(signal(d),trend=1,slow=1,fast=1)
            self.assertEqual(scale(x),1 if d==1 else .5)

    def test_fee_floor_both_directions(self):
        for d in (1,-1):
            w=wallet()
            new_day(w,START)
            open_paper(w,signal(d,'B_pull'),100,.0007,'H')
            first=Bar(START,100,103,99.5,102,1) if d==1 else Bar(START,100,100.5,97,98,1)
            self.assertIsNone(advance(w,first,.0007,.0002,False,'H'))
            self.assertTrue(w['pos']['partial'])
            row=advance(w,Bar(START+H,100+2*d,103,97,100,1),.0007,.0002,False,'H')
            self.assertGreater(d*(row['last_price']-100),0)
            self.assertGreater(row['net'],0)

    def test_depth(self):
        b=dict(ts=1,asks=[[101,1],[102,2]],bids=[[99,1],[98,2]])
        self.assertEqual(book_fill(b,1,2,10)['vwap'],101.5)
        self.assertEqual(book_fill(b,-1,2,10)['vwap'],98.5)
        for d,q,t in [(1,4,5),(1,0,1),(-1,1,40000)]:
            with self.assertRaises(ValueError):book_fill(b,d,q,t)
        with self.assertRaises(ValueError):book_fill(dict(b,bids=[[102,1]]),1,1,1)

    def test_delayed_forward(self):
        ledger=dict(wallet=wallet(),rows=[],opens=[],pending=dict(signal(),fast=.1,slow=.2,trend=.3))
        data={'BTC':[Bar(START+i*H,100,100,98,99,1) for i in range(3)]}
        settle(ledger,data,START,START+3*H,'PGH')
        self.assertEqual(len(ledger['rows']),1)
        self.assertEqual(ledger['rows'][0]['t'],START+H)
        self.assertLess(ledger['wallet']['cash'],1)
