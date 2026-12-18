"""One normalized paper wallet. Each event uses closed bars only."""
from collections import defaultdict
from .sessions import M,H,phase
from .feed import COINS
from duo_rules import frames,kim,bul

def signals(data,start,end):
    bytime=defaultdict(list)
    for s,a in data.items():
        if len(a)!=210+(end-start)//M or any(b.t!=start+(j-210)*M for j,b in enumerate(a)):
            raise ValueError('minute alignment')
        def add(i,name,d,sl,tp):
            if i<210 or i>len(a):return
            p=a[i-1].c
            risk=d*(p-sl)/p
            reward=d*(tp-p)/p
            if not .003<=risk<=.03 or reward<max(.006,1.5*risk):return
            if any(not b.v for b in a[i-15:i]):return
            bytime[i].append((s,name,d,p,sl,tp,min(reward/risk,4)))
        f=frames(a,1)
        for fn in (bul,kim):
            for j,name,d,sl,tp in fn(f):
                if j>=210:add(j+1,name,d,float(sl),float(tp))
        # First confirmed break or failed break of the opening 15-minute range.
        if len(a)<230:continue
        opening=a[210:225]
        if min(b.v for b in opening)<=0:continue
        hi=max(b.h for b in opening)
        lo=min(b.l for b in opening)
        for i in range(230,min(len(a)+1,210+181),5):
            p=a[i-1].c
            prev=a[i-6].c
            if prev<=hi<p:add(i,'O_high',1,lo,p+2*(p-lo))
            if prev>=lo>p:add(i,'O_low',-1,hi,p-2*(hi-p))
            if prev>hi>p:add(i,'F_high',-1,max(b.h for b in a[i-10:i]),lo)
            if prev<lo<p:add(i,'F_low',1,min(b.l for b in a[i-10:i]),hi)
    return bytime

def simulate(data,book,start,end,universe,rules,capital,rates,fee=.0007,delay=1):
    cash=capital
    rows=[]
    busy=210
    cooldown={}
    stopped=0
    last=210+(end-start)//M
    marks=[]
    for j in sorted(book):
        i=j+delay
        if i<busy or i>=last or len(rows)>=4 or stopped>=3 or cash<=capital*.992:continue
        t=start+(i-210)*M
        pool=[x for x in book[j] if x[0] in universe and x[1][0] in rules
              and phase(t,x[0] in COINS)=='open' and i>=cooldown.get(x[0],0)]
        pool=[x for x in pool if not any(y[0]==x[0] and y[2]!=x[2] for y in pool)]
        if not pool:continue
        s,rule,d,ref,sl,tp,_=max(pool,key=lambda x:(x[-1],x[0],x[1]))
        a=data[s]
        p=a[i].o
        risk=d*(p-sl)/p
        if not a[i].v or abs(p/ref-1)>.003 or not .003<=risk<=.03 or d*(tp-p)/p<max(.006,1.5*risk):continue
        qty=min(.25*cash,.002*cash/(risk+.004))/p
        funding=0.
        for k in range(i,last):
            b=a[k]
            if (rates is None or rates) and k>i and b.t%(8*H)==0:
                funding+=qty*b.o*(.0002 if rates is None else rates[s,b.t]*d)
            if not b.v:continue
            adverse,best=(b.l,b.h) if d==1 else (b.h,b.l)
            if d*(b.o-sl)<=0:reason,px='gap',b.o
            elif k>=last-(1 if end-start>10*H else 5):reason,px='session',b.o
            elif k-i>=90:reason,px='time',b.o
            elif d*(adverse-sl)<=0:reason,px='stop',sl
            elif d*(best-tp)>=0:reason,px='target',tp
            else:
                marks.append(cash+qty*(d*(b.c-p)-fee*(p+b.c))-funding)
                continue
            break
        else:raise ValueError('no tradable close '+s+' '+str(t))
        costs=qty*fee*(p+px)
        pnl=qty*d*(px-p)-costs-funding
        rows.append(dict(sym=s,rule=rule,d=d,entry=t,exit=b.t,price=p,close=px,
                         reason=reason,fees=costs,funding=funding,net=pnl/cash))
        cash+=pnl
        marks.append(cash)
        stopped+=int(reason in ('gap','stop'))
        busy=k+1
        cooldown[s]=k+31
    return cash,rows,marks
