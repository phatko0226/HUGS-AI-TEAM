"""Offline OHLC experiment. No exchange account or order interface."""
from trend_data import COINS,STEP,START,END,Path,parse,csv,utc,sys
from statistics import median
from collections import Counter
from math import prod
import json
DAY=6*STEP
DEV=utc('2025-06-01')
BLIND=utc('2022-01-01')
def load(root):
    data={}
    for s in COINS:
        with (root/(s+'_4H.csv')).open() as f:a=[parse(r) for r in csv.reader(f)]
        assert [x.t for x in a]==list(range(START,END,STEP)) and sum(x.v==0 for x in a)<=1
        data[s]=a
    return data

def setup(a,i,n,style):
    w=a[i-200:i]
    if not all(b.v for b in w[-20:]):return
    y=w[-1]
    before=w[-n-1:-1]
    hi=max(x.h for x in before)
    lo=min(x.l for x in before)
    if style=='pull':
        avg=sum(x.c for x in w[-25:])/25
        if not y.l<=avg<=y.h:return
        d=1 if y.c>avg else -1
        if d*(y.c-y.o)<=0 or d*(y.c-w[-2].c)<=0:return
    elif y.c>hi:d=1
    elif y.c<lo:d=-1
    else:return
    if style!='plain':
        fast=sum(x.c for x in w[-25:])/25
        slow=sum(x.c for x in w)/200
        if d*(fast-slow)<=0 or d*(y.c-fast)<=0:return
        if y.v<median(x.v for x in w[-21:-1]):return
    atr=sum(max(x.h,p.c)-min(x.l,p.c) for x,p in zip(w[-20:],w[-21:-1]))/20
    if atr/y.c<.005:return
    return d,atr,y.v/median(x.v for x in w[-21:-1])

def close(a,i,end,d,risk,method):
    p=a[i].o
    stop=p-d*risk
    target=p+2*d*risk
    funding=0
    peak=p
    for j in range(i,min(i+60,end)):
        x=a[j]
        if j>i and x.t%(2*STEP)==0:funding+=x.o/p
        if not x.v:continue
        bad,good=(x.l,x.h) if d==1 else (x.h,x.l)
        if d*(bad-stop)<=0:
            return j,(x.o if d*(x.o-stop)<0 else stop),funding,'stop'
        if method=='fixed' and d*(good-target)>=0:return j,target,funding,'target'
        if d*(good-peak)>0:peak=good
        if method=='trail' and d*(peak-p)>risk:
            stop=peak-d*1.5*risk
        if method=='channel' and j>=i+9:
            edge=min(b.l for b in a[j-9:j+1]) if d==1 else max(b.h for b in a[j-9:j+1])
            if d*(edge-stop)>0:stop=edge
    return j,a[j].c,funding,'timeout'

def run(data,start,end,n,style,method,side=0,delay=0,omit=''):
    i=(start-START)//STEP
    limit=(end-START)//STEP
    assert i>=200 and limit<=(END-START)//STEP
    rows=[]
    while i+delay<limit:
        options=[]
        for sym,a in data.items():
            if sym==omit:continue
            signal=setup(a,i,n,style)
            if signal and side in (0,signal[0]):
                d,atr,strength=signal
                options.append((strength,sym,d,atr))
        if not options:
            i+=1
            continue
        _,sym,d,atr=max(options)
        a=data[sym]
        i+=delay
        if not a[i].v:
            i+=1
            continue
        p=a[i].o
        risk=2*atr
        weight=min(.25,.0025/(risk/p+.006))
        j,px,f,why=close(a,i,limit,d,risk,method)
        rows.append(dict(t=a[i].t,exit=a[j].t,symbol=sym,side=d,entry=p,price=px,
                         stop=p-d*risk,weight=weight,gross=weight*d*(px/p-1),
                         turnover=weight*(1+px/p),fund=weight*f,reason=why))
        i=j+1
    return rows

def net(x,cost=7,carry=2):
    return x['gross']-(cost*x['turnover']+carry*x['fund'])/10000

def stats(r,cost=7,carry=2):
    eq=high=1
    dd=0
    for x in r:
        eq*=1+net(x,cost,carry)
        high=max(high,eq)
        dd=max(dd,1-eq/high)
    return round((eq-1)*100,5),round(dd*100,5)

def report(r):
    return [len(r),sum(net(x)>0 for x in r),stats(r,0,0)[0],stats(r,7,0)[0],
            *stats(r),stats(r,10,4)[0],stats(sorted(r,key=net)[:-1])[0]]

if __name__=='__main__':
    data=load(Path(sys.argv[1]))
    for n,style in [(20,'plain'),(20,'trend'),(55,'trend'),(20,'pull')]:
        for method in ['fixed','trail','channel']:
            r=run(data,DEV,END,n,style,method)
            print(n,style,method,report(r),[stats([x for x in r if x['side']==d])[0] for d in (1,-1)])
