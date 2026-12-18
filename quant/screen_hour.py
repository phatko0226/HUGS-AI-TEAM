"""Hourly control plus minute VWMA rejection and confirmation tests."""
import json,sys
from pathlib import Path
from statistics import median
from chart_review import turn,regime
from screen_replay import DEV,TEST,MARKETS,MIN,H,read,resolve,simulate,utc,summary
from portfolio import day
from screen_signals import levels

MODES=('control','rejection','directional','combined')

def rejection_exit(s,price,path,rates):
    # A minute closes back through a pre-entry VWMA after testing it.
    # Only take profit on the next actual print. Original stop stays active.
    d=s.side
    for i,b in enumerate(path[:-1]):
        if not b.v:continue
        best=b.h if d==1 else b.l
        if d*(best-s.level)>=0 and d*(b.c-s.level)<0 and d*(b.c/price-1)>.0014:
            j=next((j for j in range(i+1,len(path)) if path[j].v),None)
            if j is None:break
            x=path[j]
            path=path[:j]+[x._replace(h=x.o,l=x.o,c=x.o)]
            ex,ratio,carry,reason,p=resolve(s,price,path,False,rates)
            return ex,ratio,carry,('reject' if reason=='time' else reason),p
    return resolve(s,price,path,False,rates)

def scan(root,sym,start,end):
    a,f,h=(read(root,sym,b) for b in ('1m','5m','1H'))
    unknown=root.name=='pair_blind'
    if not unknown:
        rates={int(k):v for k,v in json.loads((root/(sym+'_rates.json')).read_text()).items()}
        assert set(range(start,end,8*H))<=rates.keys()
    assert a[199].t<start and h[79].t<start and f[20].t<start
    assert all(z[-1].t+n*MIN>=end for z,n in ((a,1),(f,5),(h,60)))
    freeze=0
    for i in range((start-a[0].t)//MIN,(end-a[0].t)//MIN):
        t=a[i].t
        if abs(a[i-1].c/a[i-2].c-1)>.1:freeze=t+80*H
        if t<freeze or t%H or not a[i].v:continue
        j=(t-f[0].t)//(5*MIN)
        k=(t-h[0].t)//H
        hh=h[k-80:k]
        assert hh[-1].t+H==f[j-1].t+5*MIN==t
        price=a[i].o
        if abs(price/a[i-1].c-1)>.01 or not all(v.v for v in a[i-60:i]):continue
        for s in turn(hh,t,60):
            d=s.side
            if (d*(f[j-1].c-f[j-2].c)<=0 or d*(f[j-1].c-f[j-1].o)<=0
                    or f[j-1].v<median(v.v for v in f[j-21:j-1])):continue
            risk=d*(price-s.stop)/price
            gain=d*(s.target-price)/price
            if not 0<risk<=.02 or gain<max(.0035,1.5*risk):continue
            stop=min(end,t+3*H,(day(t)+1)*24*H-9*H)
            path=a[i:i+(stop-t)//MIN]
            # Missing historical funding: adverse 10 bp per hour crossed.
            if unknown:rates={u:d*.001 for u in range(t+H,stop,H)}
            state=regime(hh)
            directional=state in ('down' if d==1 else 'up','extended')
            vw=levels(a[i-200:i])[-1]
            for mode in MODES:
                if mode in ('directional','combined') and not directional:continue
                if mode in ('rejection','combined'):
                    outcome=rejection_exit(s._replace(level=vw),price,path,rates)
                else:outcome=resolve(s,price,path,False,rates)
                ex,ratio,carry,why,partial=outcome
                yield dict(t=t,exit=ex,mode=mode,symbol=sym,rule=s.name,side=d,state=state,
                           entry=price,stop=s.stop,target=s.target,level=vw,risk=risk,
                           ratio=ratio,carry=carry,reason=why,partial=partial,estimated=unknown)

def replay(root,periods):
    rows=[r for (start,end),loc in periods for sym in MARKETS
          for r in scan(root/loc,sym,utc(start),utc(end))]
    rows.sort(key=lambda x:(x['t'],x['symbol']))
    return {g:simulate([x for x in rows if x['mode']==g])['trades'] for g in MODES}

if __name__=='__main__':
    root=Path(sys.argv[1])
    data=replay(root,{'dev':DEV,'test':TEST}[sys.argv[2]])
    for g,rows in data.items():
        print(g,[round(x,5) for x in summary(rows)])
    (root/sys.argv[3]).write_text(json.dumps(data,allow_nan=False),encoding='utf8')
