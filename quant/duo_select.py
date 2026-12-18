"""Extra checks on the original intraday hypotheses. No post-entry features."""
from duo_replay import *
from duo_rules import ema,roll
import numpy as np
def filters(a,sym,start,end,n):
    f=frames(a,n)
    o,h,l,c,v=f
    ma=roll(c,120)
    high=roll(h,36,np.max)
    low=roll(l,36,np.min)
    for x in replay(a,sym,start,end,n):
        if not x['tactical']:continue
        k=(x['t']-a[0].t)//(MIN*n)-1
        d=x['side']
        # Require room for friction, high volatility and directional context.
        if x['risk']<.005:continue
        if x['rule']=='K_triangle' and d*(c[k]-ma[k])<=0:continue
        if x['rule']=='K_recover' and d*(c[k]-ma[k])>=0:continue
        if x['rule']=='B_pull' and (high[k]-low[k])/c[k]<.025:continue
        yield x

def books(mode):
    candidates=[]
    for (start,end),sub in (DEV if mode=='dev' else [(p,None) for p in (TEST if mode=='test' else EQUITY)]):
        if sub:start,end=utc(start),utc(end)
        for sym in (RWA if mode=='equity' else COINS):
            root=OUT/'equity' if mode=='equity' else OUT
            a=read(OUT.parent/sub,sym,'1m') if sub else window(root,sym,'1m',start-1440*MIN,end,False)
            # Secondary verification of cost floor using 5 and 15 minute bars.
            for n in (5,15):candidates.extend(filters(a,sym,start,end,n))
    candidates.sort(key=lambda x:(x['t'],x['symbol'],x['rule']))
    result={}
    for name in ('K','B'):
        for n in (5,15):
            rows=[x for x in candidates if x['rule'].startswith(name) and x['n']==n]
            result[name+str(n)]=simulate(rows)['trades']
    return result

if __name__=='__main__':
    data=books(sys.argv[1])
    for g,r in data.items():print(g,summary(r))
    (OUT/sys.argv[2]).write_text(json.dumps(data,allow_nan=False),encoding='utf8')
