import unittest
from setups import Bar, Signal, detect, confirmed,snapshot
from context_signals import bands, session, eligible, MIN, joint
from portfolio import day,simulate
from compare import close
from universe import instrument, scan
from okx_plan import preview

class Cases(unittest.TestCase):
    def test_market(self):
        self.assertEqual(instrument("SPCX"),"SPCX-USDT-SWAP")
        for x in ("SPACE","SPACEX","BTC-USDT","ADA"):
            with self.assertRaises(ValueError):instrument(x)
        self.assertEqual(scan("BTC",60000,lambda *a:[])["action"],"HOLD")

    def test_no_future(self):
        rows=[[str(i*MIN),"5","6","4","5","1","1","1","1"] for i in range(81)]
        now=80*MIN
        self.assertEqual(confirmed(rows,"1m",now),confirmed(rows[:-1],"1m",now))
        for a in (rows[1:],rows[:70]+rows[71:],rows+[rows[1]]):
            with self.assertRaises(ValueError):confirmed(a,"1m",now)

    def test_short_and_gap(self):
        s=Signal("flip",-1,0,102,96,101)
        self.assertEqual(close(s,[Bar(1,103,105,90,91,1)]),(1,103,"stop"))
        self.assertEqual(close(s,[Bar(1,100,101,95,96,1)]),(1,96,"target"))

    def test_flip(self):
        a=[Bar(i*3600000,10,11,9,10,20) for i in range(78)]
        a.extend([Bar(78*3600000,10,13,10,12,30),Bar(79*3600000,12,13,10,12,20)])
        self.assertIn(("flip",1),[(s.name,s.side) for s in detect(a,"1H")])
        b=[Bar(x.t,30-x.o,30-x.l,30-x.h,30-x.c,x.v) for x in a]
        self.assertIn(("flip",-1),[(s.name,s.side) for s in detect(b,"1H")])

    def test_abc_and_triangle(self):
        a=[Bar(i*3600000,100,101,99,100,10) for i in range(80)]
        a[67]=a[67]._replace(h=110)
        a[71]=a[71]._replace(l=90)
        a[76]=a[76]._replace(h=105)
        a[-1]=a[-1]._replace(o=95,h=96,l=82,c=84)
        s=next(x for x in detect(a,"1H") if x.name=="abc")
        self.assertAlmostEqual(s.stop,72.64)
        self.assertEqual(s.target,90)
        a[77]=a[77]._replace(l=83)
        self.assertNotIn("abc",[s.name for s in detect(a,"1H")])
        for i in range(54,78):
            n=(i-54)//8
            a[i]=Bar(i*3600000,100,110-n,90+n,100,10)
        a[78]=Bar(78*3600000,95,95,87,88,10)
        a[79]=Bar(79*3600000,88,95,87,94,10)
        s=next(x for x in detect(a,"1H") if x.name=="triangle")
        self.assertEqual((s.side,s.target,s.stop),(1,100,87))

    def test_session(self):
        self.assertTrue(session(870*MIN))
        self.assertFalse(session(990*MIN))
        self.assertFalse(eligible("scalp",-1,"up"))
        self.assertEqual(bands([1,1,1,1],4),(1,1))

    def test_preview(self):
        m=dict(instId="BTC-USDT-SWAP",state="live",ctType="linear",settleCcy="USDT",
               ctValCcy="BTC",ctMult="1",ctVal=".01",lotSz=".01",minSz=".01",tickSz=".1",maxLmtSz="100")
        a=dict(mode="net_mode",margin="isolated",positions=[],orders=[],locked=False,
               asof=0,start_day=day(0),opening_usdt=1000,equity_usdt=1000,free_usdt=990,leverage=3)
        for d in (1,-1):
            s=Signal("flip",d,0,50000-d*500,50000+d*1000,50000)
            p=preview("BTC",s,m,a,0,50000)
            self.assertEqual(p["side"],"buy" if d>0 else "sell")
            self.assertLessEqual(float(p["sz"])*.01*650,2.5)
            for change in (dict(locked=True),dict(equity_usdt=990),dict(positions=[1]),
                           dict(orders=[1]),dict(asof=-6000),dict(leverage=6),dict(start_day=-1)):
                with self.assertRaises(ValueError):preview("BTC",s,m,a|change,0,50000)

    def test_loss_budget(self):
        x=dict(side=1,entry=100,exit=99,stop=99,size=.25,funding=0)
        rows=[dict(**x,end=i*MIN,exit_bar=i*MIN) for i in range(50)]
        s=simulate(rows,False,7)
        self.assertLess(s["n"],10)
        self.assertLessEqual(s["dd"],1)
        self.assertEqual(simulate([],True,7)["net"],None)
