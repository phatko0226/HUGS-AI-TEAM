"""Two independent sets of hypotheses. Signal index i means the just closed candle."""
import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

def roll(a,n,op=np.mean):
    z=np.full(len(a),np.nan)
    z[n-1:]=op(sliding_window_view(a,n),axis=1)
    return z

def lag(a,n=1):
    return np.r_[np.full(n,np.nan),a[:-n]]

def ema(a,n):
    out=np.empty(len(a))
    out[0]=a[0]
    for i in range(1,len(a)):out[i]=out[i-1]+2/(n+1)*(a[i]-out[i-1])
    return out

def frames(bars,n):
    a=np.array(bars[:len(bars)//n*n],dtype=float).reshape(-1,n,6)
    return a[:,0,1],a[:,:,2].max(1),a[:,:,3].min(1),a[:,-1,4],a[:,:,5].sum(1)

def kim(ohlcv):
    o,h,l,c,v=ohlcv
    mid=roll(c,20)
    wide=2*roll(c,20,np.std)
    fast=4*roll(o,4,np.std)
    atr=lag(roll(h-l,20))
    active=roll(v,20,np.min)>0
    for d in (1,-1):
        hi,lo=(h,l) if d==1 else (-l,-h)
        p=d*c
        roof=lag(roll(hi,5,np.max))
        floor=lag(roll(lo,5,np.min))
        old_hi=lag(roof,5)
        old_lo=lag(floor,5)
        # After an impulse, recover half of the last large down body and hold its low.
        shock=(d*(o-c)>=1.5*atr)&((lo<=d*mid-wide)|(lo<=d*roll(o,4)-fast))
        last=np.maximum.accumulate(np.where(shock,np.arange(len(c)),-1000))
        for i in np.where(active&(p>lag(p))&(p>d*o)&(np.arange(len(c))-last<=8))[0]:
            j=last[i]
            if j<20 or j==i:continue
            half=d*(o[j]+c[j])/2
            if p[i-1]>=half or p[i]<half or lo[j+1:i+1].min()<lo[j]-.25*atr[j]:continue
            target=max(hi[j],hi[j-5:j].max())
            yield int(i),'K_recover',d,float(d*(lo[j:i+1].min()-.1*atr[j])),float(d*target)
        # A contracting range and MA reclaim. Prior swing is the exit reference.
        flag=active&(roof<old_hi)&(floor>old_lo)&(p>roof)&(p>d*mid)&(p>d*o)&(lag(p)<=lag(roof))
        swing=lag(roll(hi,40,np.max),5)
        for i in np.where(flag&(swing>p))[0]:
            yield int(i),'K_triangle',d,float(d*(floor[i]-.1*atr[i])),float(d*swing[i])

def bul(ohlcv):
    o,h,l,c,v=ohlcv
    e7,e25,e50,e200=[ema(c,n) for n in (7,25,50,200)]
    vw=roll(v*c,100,np.sum)/np.maximum(roll(v,100,np.sum),1e-12)
    active=(roll(v,30,np.min)>0)&(np.arange(len(c))>=200)
    atr=lag(roll(h-l,20))
    for d in (1,-1):
        hi,lo=(h,l) if d==1 else (-l,-h)
        p=d*c
        # Second crossing of VWMA after a failed first break. Aim for the 200 EMA.
        through=(p>d*vw)&(lag(p)<=d*lag(vw))
        twice=lag(roll(through.astype(float),10,np.max))>0
        cross=active&through&twice&(d*e200>p)&(p>d*o)&(v>lag(roll(v,20)))
        guard=roll(lo,5,np.min)-.1*atr
        for i in np.where(cross)[0]:
            yield int(i),'B_cross',d,float(d*guard[i]),float(e200[i])
        # First retracement to EMA25 after a strong move. No averaging down.
        peak=lag(roll(hi,12,np.max))
        touch=(lo<=d*e25)&(p>=d*e25)
        above=lag(roll(lo-d*e25,6,np.min))>0
        flag=active&touch&above&(d*(e7-e25)>0)&(d*(e25-e50)>0)&(d*(e50-e200)>0)
        flag&=(peak-lag(p,20)>3*atr)&(d*(e25-vw)>0)
        for i in np.where(flag)[0]:
            yield int(i),'B_pull',d,float(d*(lo[i]-.25*atr[i])),float(d*peak[i])
