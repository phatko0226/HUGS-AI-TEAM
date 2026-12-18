"""Deterministic virtual broker. Capital is normalized, never sent anywhere."""
from .history import H
from portfolio import day

def wallet():
    return dict(cash=1.,value=1.,opening=1.,day=None,locked=False,pos=None)

def new_day(w,t):
    if day(t)!=w['day']:
        w.update(day=day(t),opening=w['value'],locked=False)

def enter(w,x,price,fee=.0007):
    if w['pos'] or w['locked']:return False
    side=x['d']
    risk=side*(price-x['sl'])/price
    gain=side*(x['tp']-price)/price
    if abs(price/x['price']-1)>.003 or not .004<=risk<=.08 or gain<max(.005,1.5*risk):return False
    room=w['value']-.991*w['opening']
    budget=min(w['cash']*.0025,room)
    if budget<=0:return False
    # Size falls with volatility, including in high correlation markets.
    cap=.25*min(1,.015/x['vol'])*(.75 if abs(x['breadth'])==1 else 1)
    units=min(w['cash']*cap,budget/(risk+.004))/price
    if units*price<w['cash']*.005:return False
    w['pos']=dict(sym=x['sym'],rule=x['rule'],state=x['state'],t=x['t'],d=side,
        price=price,initial=x['sl'],stop=x['sl'],target=x['tp'],units=units,left=units,
        realized=0.,fees=price*units*fee,carry=0.,slow=False,trail=[],partial=False,
        score=x.get('score'),at_entry=w['cash'])
    return True

def mark(w,p):
    z=w['pos']
    if not z:return w['cash']
    return w['cash']+z['realized']-z['fees']-z['carry']+z['left']*z['d']*(p-z['price'])

def sell(w,p,qty,fee):
    z=w['pos']
    z['realized']+=qty*z['d']*(p-z['price'])
    z['fees']+=qty*p*fee
    z['left']-=qty

def step(w,b,fee=.0007,carry=.0002,force=False):
    """One closed hour. Same-bar ambiguity goes to the stop."""
    z=w['pos']
    if not z:return None
    new_day(w,b.t)
    d=z['d']
    if b.t>z['t'] and b.t%(8*H)==0:z['carry']+=z['left']*b.o*carry
    if not b.v:
        w['locked']=True
        z['slow']=True
        return None
    # Net liquidation value is affine in price. Solve for the daily exit.
    daily=(.991*w['opening']-mark(w,0))/(z['left']*(d-fee))
    adverse,best=(b.l,b.h) if d==1 else (b.h,b.l)
    guard=d*(daily-z['stop'])>0
    level=daily if guard else z['stop']
    age=(b.t-z['t'])//H+1
    trailing=z['rule'][0] in 'BQ'
    reason=None
    if d*(b.o-level)<=0:
        reason='day_gap' if guard else 'gap'
        px=b.o
    elif z['slow']:
        reason,px='early',b.o
    elif d*(adverse-level)<=0:
        reason='day_limit' if guard else 'stop'
        px=level
    elif not z['partial'] and d*(best-z['target'])>=0:
        if trailing:
            sell(w,z['target'],.5*z['units'],fee)
            z['partial']=True
        else:
            reason,px='target',z['target']
    if not reason and (force or age>=120):
        reason,px=('sample_end' if force else 'expiry'),b.c
    if reason:
        sell(w,px,z['left'],fee)
        w['cash']=mark(w,px)
        w.update(value=w['cash'],pos=None)
        if reason.startswith('day') or w['cash']<=.991*w['opening']:w['locked']=True
        return {**{k:v for k,v in z.items() if k not in ('trail','left','slow')},'exit':b.t,
                'last_price':px,'reason':reason,'net':w['cash']/z['at_entry']-1}
    z['trail']=(z['trail']+[adverse])[-20:]
    if z['partial']:
        line=min(z['trail']) if d==1 else max(z['trail'])
        if d*(line-z['stop'])>0:z['stop']=line
    if z['rule'].startswith('B') and age==8 and not z['partial']:
        z['slow']=d*(b.c-z['price'])<.25*abs(z['price']-z['initial'])
    w['value']=mark(w,b.c)
    return None
