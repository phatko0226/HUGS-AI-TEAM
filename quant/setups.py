"""Directional research hypotheses. All numeric filters except documented ratios are proxies."""
import math
from statistics import median
from typing import NamedTuple

SOURCES = {
    "scalp": ("5m", "A7YcQvgkVZc:742", "Y1pC1ft8uf4:1906", "Qom3JtEaHbU:1467"),
    "wick": ("5m", "CJIHj9KGSSk:538", "CJIHj9KGSSk:892"),
    "flip": ("1H", "x3TfwV2HecU:326", "KBuT-B9vCxo:184"),
    "abc": ("1H", "g87eKeb3Iis:1652", "riF37rOaqtA:201"),
    "triangle": ("1H", "A-jtWMNC4mU:3381", "LqM8mfPh2D0:0", "0ki37dO3rOM:0"),
}
STEP={"1m":60000,"1H":3600000,"5m":300000,"15m":900000}
class Bar(NamedTuple):
    t:int
    o:float
    h:float
    l:float
    c:float
    v:float

def parse(row):
    if len(row)!=9 or row[8]!="1":
        raise ValueError("unconfirmed")
    b=Bar(int(row[0]),*map(float,row[1:6]))
    if not (all(math.isfinite(x) for x in b) and b.v>=0 and
            0<b.l<=min(b.o,b.c)<=max(b.o,b.c)<=b.h):
        raise ValueError("invalid OHLCV")
    return b

class Signal(NamedTuple):
    name:str
    side:int
    end:int
    stop:float
    target:float
    level:float

def pivot(w):
    b=w[2]
    others=w[:2]+w[3:]
    hi=b.h>max(x.h for x in others)
    lo=b.l<min(x.l for x in others)
    return (2,0) if hi and lo else (1,b.h) if hi else (-1,b.l) if lo else (0,0)

def detect(a,bar):
    # a always ends with a confirmed candle. No use of a subsequent opening price.
    x=a[-1]
    end=x.t+STEP[bar]
    out=[]
    def add(name,d,stop,level,target=None):
        risk=d*(x.c-stop)
        if target is None: target=x.c+d*2*risk
        if risk>0 and d*(target-x.c)>0 and min(stop,target)>0:
            out.append(Signal(name,d,end,stop,target,level))
    vol=median(b.v for b in a[-21:-1])
    if vol<=0 or x.v<=0:return []
    if bar=="1m":return []
    if bar=="5m":
        ma=sum(b.c for b in a[-51:-1])/50
        fast=sum(b.c for b in a[-26:-1])/25
        # Simple rolling RSI proxy, calculated before the reversal candle.
        delta=[b.c-p.c for p,b in zip(a[-16:-2],a[-15:-1])]
        movement=sum(map(abs,delta))
        rsi=50 if not movement else 100*sum(max(0,y) for y in delta)/movement
        for d in (1,-1):
            edge=x.l if d==1 else x.h
            wick=min(x.o,x.c)-x.l if d==1 else x.h-max(x.o,x.c)
            if d*(x.c-x.o)<=0:continue
            if (d*(fast-ma)>0 and d*(a[-2].c-ma)>0 and d*(edge-ma)<=0
                    and d*(x.c-ma)>0 and x.v>=vol):
                add("scalp",d,edge,ma)
            if (d*(50-rsi)>=20 and wick>=.35*(x.h-x.l) and x.v>=1.5*vol):
                add("wick",d,edge,x.c)
        return out
    prev=a[-2]
    base=a[-22:-2]
    top=max(b.h for b in base)
    bottom=min(b.l for b in base)
    if prev.v>median(b.v for b in base):
        if prev.c>top and x.l<=top<x.c and x.l>bottom:add("flip",1,x.l,top)
        if prev.c<bottom and x.h>=bottom>x.c and x.h<top:add("flip",-1,x.h,bottom)
    piv=[]
    for j in range(len(a)-4,1,-1):
        kind,px=pivot(a[j-2:j+3])
        if kind==2:break
        if kind:piv.append((kind,px,j))
        if len(piv)==3:break
    if len(piv)==3:
        (d,b,j),(q,v,_),(r,u,_)=piv
        # Mirror the H-L-H template for shorts. C cannot touch before B confirmation.
        if d==r==-q and d*(u-b)>0 and d*(b-v)>0 and len(a)-1-j<=14:
            length=u-v
            zone=b-length
            stop=b-1.618*length
            if (0<=d*(zone-x.c)<=.272*abs(length) and x.l< x.c <x.h and
                all(d*((z.l if d==1 else z.h)-zone)>0 for z in a[j:-1]) and
                all(d*((z.h if d==1 else z.l)-b)<0 for z in a[j+1:]) and
                d*((x.l if d==1 else x.h)-stop)>0):
                add("abc",d,stop,zone,v)
    # Frozen three-block contraction, then sweep the initial extreme and recover.
    for width in (8,4,12):
      for lag in range(1,7):
        k=len(a)-lag-1
        blocks=[a[i:i+width] for i in range(k-3*width,k,width)]
        high=[max(y.h for y in z) for z in blocks]
        low=[min(y.l for y in z) for z in blocks]
        if not (high[0]>high[1]>high[2] and low[0]<low[1]<low[2]):continue
        mid=(high[0]+low[0])/2
        path=a[k:]
        if (all(z.c<low[0] for z in path[:-1]) and low[0]<x.c<mid
                and max(z.h for z in path)<high[0]):
            add("triangle",1,min(z.l for z in path),low[0],mid)
            return out
        if (all(z.c>high[0] for z in path[:-1]) and high[0]>x.c>mid
                and min(z.l for z in path)>low[0]):
            add("triangle",-1,max(z.h for z in path),high[0],mid)
            return out
    return out

def confirmed(rows,bar,now):
    step=STEP[bar]
    end=now//step*step
    a=sorted((parse(r) for r in rows if int(r[0])<end and r[8]!="0"))
    if len(a)<80 or a[-1].t!=end-step or any(y.t-x.t!=step for x,y in zip(a,a[1:])):
        raise ValueError("missing, stale or duplicate")
    if end%step or any(b.t%step for b in a):raise ValueError("misaligned")
    return a[-80:]

def snapshot(rows,bar,now):
    try:
        signals=detect(confirmed(rows,bar,now),bar)
    except (ValueError,IndexError,TypeError,KeyError,ArithmeticError):
        return []
    return signals if len({s.side for s in signals})<=1 else []
