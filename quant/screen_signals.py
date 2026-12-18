"""Offline candidates from chart observations. All thresholds are research assumptions."""
from setups import Signal
from statistics import median
from context_signals import MIN

def levels(bars):
    """IDaQzeWpvKQ at 13s. SMA used where smoothing not specified."""
    if len(bars)<200:
        raise ValueError("need 200 closed bars")
    v=sum(b.v for b in bars[-100:])
    if not v:
        raise ValueError("no volume")
    return (*(sum(b.c for b in bars[-n:])/n for n in (7,25,50,100,200)),
            sum(b.v*b.c for b in bars[-100:])/v)

def candidates(bars, end):
    # Never look at the entry minute. Require fresh candles.
    if len(bars)<200 or bars[-1].t+MIN!=end:
        raise ValueError("not aligned with last close")
    if any(not b.v for b in bars[-60:]):
        return
    x,y=bars[-2:]
    spread=x.h-x.l
    if spread<=0 or y.h<=y.l:return
    med=median(b.v for b in bars[-22:-2])
    width=median(b.h-b.l for b in bars[-22:-2])
    if not med or not width:return
    if abs(x.c-x.o)<width and spread<width:return
    m7,m25,m50,m100,m200,vw=levels(bars)
    for d in (1,-1):
        low=min(x.l,y.l) if d==1 else max(x.h,y.h)
        stop=low-d*.1*width
        risk=d*(y.c-stop)
        if risk<=0 or d*(y.c-y.o)<=0:continue
        # ZPoYoxf-9MQ, fNduARAOuII. Short side is a symmetric hypothesis.
        level=(min(b.l for b in bars[-22:-2]) if d==1 else max(b.h for b in bars[-22:-2]))
        if (d*(x.c-x.o)<=-width and x.v>=2*med and d*(low-level)<0
                and d*(y.c-level)>0 and d*(y.c-(x.o+x.c)*.5)>0):
            ahead=[z for z in (m25,m50,vw,m100,m200) if d*(z-y.c)>0]
            if ahead:
                yield Signal('flush',d,end,stop,min(ahead,key=lambda z:abs(y.c-z)),level)
        # 2FU6PvB6IWk and o3dyA3QFEeo. Retest a prior breakout area.
        if not all(d*(a-b)>0 for a,b in ((m7,m25),(m25,m50),(m50,vw),(vw,m200))):continue
        top=max(b.h for b in bars[-32:-12]) if d==1 else min(b.l for b in bars[-32:-12])
        peak=max(b.h for b in bars[-12:-2]) if d==1 else min(b.l for b in bars[-12:-2])
        if (d*(peak-top)>=2*width and abs(low-top)<=width and abs(m25-top)<=width
                and d*(y.c-top)>0 and d*(y.c-x.c)>0 and y.v>=med):
            yield Signal('retest',d,end,stop,peak,top)


def squeeze(bars,end):
    """0xbfPBTrQWc 281-296 s. Two halves contract, then close outside."""
    if len(bars)<25 or bars[-1].t+MIN!=end:
        raise ValueError("unaligned")
    y=bars[-1]
    if not y.v or y.o==y.c:return
    d=1 if y.c>y.o else -1
    if d*(y.c-bars[-2].c)<=0:return
    a,b=bars[-13:-7],bars[-7:-1]
    hi,lo=max(z.h for z in b),min(z.l for z in b)
    edge=hi if d==1 else lo
    if d*(y.c-edge)<=0:return
    top,base=max(z.h for z in a),min(z.l for z in a)
    if not (base<lo<hi<top):return
    ma=sum(z.c for z in bars[-25:])/25
    if d*(y.c-ma)<=0:return
    if y.v<1.5*median(z.v for z in bars[-21:-1]):return
    yield Signal('squeeze',d,end,lo if d==1 else hi,y.c+d*(top-base),edge)
