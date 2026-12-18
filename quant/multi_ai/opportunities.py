"""Candidates are emitted only after a complete four-hour bar."""
from collections import defaultdict
from math import log, sqrt
from statistics import median
import numpy as np
from setups import detect, Bar
from duo_swing import setups
from duo_final import failure
from .history import H, COINS

RULES=('K_recover','K_triangle','K_failure','B_cross','B_pull','W_flip',
       'A_abc','A_triangle','Q_momentum','Q_relative')
STATES=('up','down','range','shock')
FAMILIES='KBWAQ'

def aggregate(a):
    if not a or a[0].t%(4*H) or any(y.t-x.t!=H for x,y in zip(a,a[1:])):
        raise ValueError('hourly continuity')
    out=[]
    for i in range(0,len(a)-3,4):
        w=[b for b in a[i:i+4] if b.v] or [a[i+3]]
        out.append(Bar(a[i].t,w[0].o,max(b.h for b in w),min(b.l for b in w),
                       w[-1].c,sum(b.v for b in w)))
    return out

def context(a,k):
    w=a[k-19:k+1]
    p=w[-1].c
    atr=sum(max(b.h,r.c)-min(b.l,r.c) for r,b in zip(a[k-20:k],w))/20
    vol=median(b.v for b in w[:-1])
    if min(b.v for b in w)<=0 or atr<=0:return None
    noise=sum(abs(b.c-r.c) for r,b in zip(a[k-20:k],w))
    return dict(price=p,atr=atr,vol=atr/p,activity=w[-1].v/vol,
                impulse=(w[-1].h-w[-1].l)/atr,
                trend=(p-a[k-20].c)/max(noise,1e-10),
                fast=log(p/a[k-30].c),slow=log(p/a[k-120].c))

def raw(a,start):
    book=defaultdict(list)
    for gen in (setups,failure):
        for k,name,d,sl,tp in gen(a):
            if k>=start:book[k].append((name,d,float(sl),float(tp)))
    for k in range(start,len(a)):
        # detect uses the interval only for timestamp and dispatch. We replace
        # its nominal timestamp with the true 4H close when emitting below.
        for s in detect(a[k-79:k+1],'1H'):
            name={'abc':'A_abc','triangle':'A_triangle','flip':'W_flip'}[s.name]
            book[k].append((name,s.side,s.stop,s.target))
    return book

def vector(x):
    d=x['d']
    core=[d,d*x['market'],d*x['trend'],d*x['rank'],d*x['breadth'],
          min(3,x['activity'])-1,min(3,x['impulse'])-1,
          min(3,x['vol']*50),min(5,x['reward'])/2,min(3,x['risk']*50)]
    group=[float(x['rule'][0]==g) for g in FAMILIES]
    z=[float(x['state']==s) for s in STATES]
    return [1.,*core,*z,*[float(x['rule']==r) for r in RULES],
            *[v*g for g in group for v in z+core[:5]]]

def candidates(data,only_last=False):
    bars={s:aggregate(data[s]) for s in COINS}
    if len({(a[0].t,len(a)) for a in bars.values()})!=1:raise ValueError('symbol alignment')
    count=len(bars['BTC'])
    if count<240:raise ValueError('warmup')
    start=count-1 if only_last else 239
    books={s:raw(a,start) for s,a in bars.items()}
    out={}
    for k in range(start,count):
        t=bars['BTC'][k].t+4*H
        cs={s:context(a,k) for s,a in bars.items()}
        if not all(cs.values()):
            out[t]=('missing',[])
            continue
        market=median(x['trend'] for x in cs.values())
        breadth=sum(1 if x['fast']>0 else -1 for x in cs.values())/len(cs)
        shock=median(x['impulse'] for x in cs.values())>2.5
        state='shock' if shock else 'up' if market>.15 and breadth>0 else 'down' if market<-.15 and breadth<0 else 'range'
        ranked=sorted(cs,key=lambda s:cs[s]['fast']/cs[s]['vol'])
        events=[]
        for j,s in enumerate(ranked):
            a=bars[s]
            x=cs[s]
            rank=j/2-1
            rules=list(books[s].get(k,[]))
            p=x['price']
            d=1 if x['fast']>0 else -1
            if t%(24*H)==0 and d*x['slow']>0 and d*x['trend']>.1:
                rules.append(('Q_momentum',d,p-d*2*x['atr'],p+d*4*x['atr']))
            if t%(12*H)==0 and d*rank==1 and d*x['fast']>2*x['vol'] and d*(p-a[k].o)>0:
                rules.append(('Q_relative',d,p-d*2*x['atr'],p+d*4*x['atr']))
            for name,d,sl,tp in rules:
                risk=d*(p-sl)/p
                edge=d*(tp-p)/p
                if not .004<=risk<=.08 or edge<max(.005,1.5*risk) or min(sl,tp)<=0:continue
                events.append(dict(t=t,sym=s,rule=name,d=d,sl=sl,tp=tp,state=state,
                    market=market,breadth=breadth,rank=rank,risk=risk,reward=edge/risk,**x))
        out[t]=(state,events)
    return out
