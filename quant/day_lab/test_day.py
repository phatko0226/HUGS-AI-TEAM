import unittest
from datetime import date,datetime,UTC
from .sessions import hours,phase,H,M,NY
from .universe import rank,permitted
from .feed import RWA,COINS,load
from .engine import signals,simulate

class SessionTest(unittest.TestCase):
    def test_clock(self):
        for day,h in [('2026-10-30',13),('2026-11-02',14)]:
            t,e=hours(date.fromisoformat(day))
            self.assertEqual(datetime.fromtimestamp(t/1000,UTC).hour,h)
            self.assertEqual(e-t,390*M)
            self.assertEqual(phase(t-1),'closed')
            self.assertEqual(phase(e-30*M),'exit_only')
            self.assertEqual(phase(e-5*M),'flatten')
            self.assertEqual(phase(e),'closed')

    def test_short_day_and_holiday(self):
        self.assertIsNone(hours(date(2026,11,26),True))
        t,e=hours(date(2026,11,27))
        self.assertEqual(e-t,210*M)
        with self.assertRaises(ValueError):hours(date(2029,1,3))

    def test_weekend(self):
        for day,n in [(date(2026,10,31),24),(date(2026,11,1),25),(date(2026,3,8),23)]:
            t,e=hours(day,True)
            self.assertIsNone(hours(day))
            self.assertEqual(e-t,n*H)
            self.assertEqual(permitted(t),list(COINS))
            self.assertEqual(phase(e-M,True),'flatten')
            self.assertEqual(phase(e-2*M,True),'open')

    def test_universe(self):
        t,_=hours(date(2026,12,14))
        names=['S'+str(i) for i in range(15)]+list(RWA)
        instruments=[dict(instCategory='3',state='live',instId=x+'-USDT-SWAP') for x in names]
        ticks=[dict(instId=x['instId'],volCcy24h=str(i+1),ts=t) for i,x in enumerate(instruments)]
        extra=rank(set(names),instruments,ticks,t)
        self.assertEqual(len(extra),10)
        self.assertEqual(extra[0][0],'S14')
        snap=dict(t=t,extra=extra)
        self.assertEqual(len(permitted(t,snap)),21)
        self.assertEqual(len(permitted(t+24*H,snap)),11)
        self.assertEqual(len(permitted(t,dict(snap,t=t+M))),11)
        self.assertFalse(rank(set(names),instruments,ticks,t+121000))

    def test_no_future_and_flat(self):
        from setups import Bar
        t,end=hours(date(2026,12,14))
        a=[Bar(t+(i-210)*M,100,100.1,99.9,100,1) for i in range(600)]
        event=('BTC','O_high',1,100,99,102,2)
        cash,rows,_=simulate({'BTC':a},{540:[event]},t,end,COINS,'O',1,{})
        self.assertEqual(rows[0]['exit'],end-5*M)
        self.assertLess(cash,1)
        self.assertFalse(simulate({'BTC':a},{580:[event]},t,end,COINS,'O',1,{})[1])
