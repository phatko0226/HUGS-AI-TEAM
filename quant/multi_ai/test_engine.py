import unittest
from setups import Bar
from .watch import settle
from .history import H, START
from .experts import learn, route
from .paper import wallet, new_day, enter, step
from .opportunities import aggregate

def signal(d=1,rule='K_recover'):
    return dict(t=START,sym='BTC',rule=rule,state='range',price=100,d=d,sl=100-d,
                tp=100+2*d,vol=.01,breadth=.2,impulse=1,reward=2,activity=1)

class Engine(unittest.TestCase):
    def setUp(self):
        self.w=wallet()
        new_day(self.w,START)

    def test_stop_first(self):
        for d in (-1,1):
            self.assertTrue(enter(self.w,signal(d),100))
            self.assertFalse(enter(self.w,signal(d),100))
            r=step(self.w,Bar(START,100,103,97,101,10))
            self.assertEqual(r['reason'],'stop')
            self.assertLess(r['net'],0)

    def test_partial(self):
        enter(self.w,signal(rule='B_pull'),100)
        step(self.w,Bar(START,100,103,100,102,10))
        z=self.w['pos']
        self.assertEqual(z['left'],z['units']/2)
        r=step(self.w,Bar(START+H,102,102,99,101,10))
        self.assertAlmostEqual(r['net'],r['realized']-r['fees']-r['carry'])

    def test_gap_lock(self):
        enter(self.w,signal(),100)
        step(self.w,Bar(START+H,80,81,79,80,1))
        self.assertTrue(self.w['locked'])
        self.assertFalse(enter(self.w,signal(),100))
        new_day(self.w,START+15*H)
        self.assertFalse(self.w['locked'])

    def test_month_boundary(self):
        trades=[dict(rule='K_recover',state='range',exit=START-1,net=.01)]*20
        m=learn(trades,START)
        self.assertEqual(m,learn(trades+[dict(trades[0],exit=START)],START))
        self.assertIsNotNone(route([signal()],m)[0])
        self.assertIsNone(route([dict(signal(),state='shock')],m)[0])
        with self.assertRaises(ValueError):route([signal()],dict(m,last=START))

    def test_stale_price_and_missing_hour(self):
        self.assertFalse(enter(self.w,signal(),100.5))
        with self.assertRaises(ValueError):
            aggregate([Bar(t,1,1,1,1,1) for t in (START,START+2*H)])

    def test_forward_idempotence(self):
        state=dict(wallet=self.w,hour=START,pending=signal(),log=[])
        data={'BTC':[Bar(START+i*H,100,101,98,100,1) for i in range(3)]}
        settle(state,data,START+H)
        self.assertFalse(state['log'])
        for _ in range(2):settle(state,data,START+3*H)
        self.assertEqual([x['action'] for x in state['log']],['paper_open','paper_exit'])
        self.assertEqual(state['log'][1]['trade']['t'],START+H)
