"""Normalized isolated-margin sensitivity. No private endpoints."""
from .data import H,M,COINS,phase

def execute(x,a,end,rates,mode='trail',fee=.0007,delay=1,leverage=3,room=.008,watch=False):
    i=x['i']+delay
    if i>=len(a) or phase(a[i].t,x['s'] in COINS)!='open':return 'cutoff'
    d=x['d']
    p=a[i].o
    sl=x['sl']
    risk=d*(p-sl)/p
    if not a[i].v or abs(p/x['p']-1)>.003:return 'missed'
    if not .003<=risk<=.032 or d*(x['tp']-p)/p<max(.007,1.35*risk):return 'slipped'
    notional=min(.25,min(.002,room)/(risk+.004))
    if notional<.005:return 'risk'
    units=left=notional/p
    fees=notional*fee
    carry=gross=0.
    partial=None
    cutoff=end-(M if x['weekend'] else 5*M)
    # Static 1% maintenance assumption, only a stress proxy, no exchange liquidation calculation.
    liq=p*(1-d/leverage)/(1-d*.01)
    mae=mfe=0.
    curve=[]
    for k in range(i,len(a)):
        b=a[k]
        if k>i and b.t%(8*H)==0 and fee:
            carry+=left*b.o*(.0002 if rates is None else d*rates[x['s'],b.t])
        if not b.v:continue
        bad,good=(b.l,b.h) if d==1 else (b.h,b.l)
        day=p+(-room-gross+carry+fees)/(left*(d-fee))+fee*p/(d-fee)
        level=day if d*(day-sl)>0 else sl
        if d*(b.o-liq)<=0:why,px='margin_gap',b.o
        elif d*(b.o-level)<=0:why,px='gap',b.o
        elif b.t>=cutoff:why,px='session',b.o
        elif k-i>=90 and mode=='timed':why,px='timeout',b.o
        elif d*(bad-level)<=0:why,px=('budget' if level==day else 'stop'),level
        elif mode=='fixed' and d*(good-x['tp'])>=0:why,px='target',x['tp']
        else:
            mae=min(mae,d*(bad/p-1))
            mfe=max(mfe,d*(good/p-1))
            if mode!='fixed':
                trigger=p+d*(risk*p)
                if not partial and d*(good-trigger)>=0:
                    q=units/2
                    gross+=q*d*(trigger-p)
                    fees+=q*trigger*fee
                    left-=q
                    partial=dict(t=b.t,p=trigger,qty=q)
                if partial:
                    trailing=min(y.l for y in a[max(i,k-9):k+1]) if d==1 else max(y.h for y in a[max(i,k-9):k+1])
                    sl=d*max(d*sl,d*trailing,d*p+p*2*fee)
            curve.append(gross+left*d*(b.c-p)-fees-carry-left*b.c*fee)
            continue
        break
    else:
        if watch and a[-1].t+M<end:
            return dict(open=True,qty=left,entry=a[i].t,price=p,stop=sl,partial=partial,net=curve[-1])
        raise ValueError(('open at close',x['s'],x['t']))
    gross+=left*d*(px-p)
    fees+=left*px*fee
    net=gross-fees-carry
    move=d*(px/p-1)
    curve.append(net)
    return dict(id=x['id'],s=x['s'],d=d,name=x['name'],entry=a[i].t,exit=b.t,price=p,stop=x['sl'],
        target=x['tp'],close=px,reason=why,partial=partial,qty=units,notional=notional,
        leverage=leverage,margin=notional/leverage,liq_proxy=liq,mfe=max(mfe,move),mae=min(mae,move),
        gross=gross,execution_cost=fees,funding=carry,net=net,curve=curve)
