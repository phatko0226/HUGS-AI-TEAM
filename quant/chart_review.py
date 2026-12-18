"""Freeze chart-derived hypotheses before unsealing the earlier October sample."""
from pair_validation import (MIN,H,MARKETS,PERIODS,detect,kim_five,confirms,eligible,
                             resolve,simulate,read,utc,day,regime,merged,Path,json,sys)
from context_signals import bands
from setups import Signal
from statistics import median
from datetime import datetime,UTC

PRIMARY='hour_confirm'
EARLY=('2026-10-01','2026-10-15')
OCT=('2026-10-15','2026-11-01')
GROUPS=('previous','swing5','swing5_confirm','swing5_time','hour_band','hour_confirm','joint_new')

def turn(seq,t,bar):
    x=seq[-1]
    if x.v<=0 or x.h<=x.l:return []
    b=bands([z.c for z in seq[-20:]],2)
    fast=bands([z.o for z in seq[-4:]],4)
    out=[]
    for i,d in enumerate((1,-1)):
        edge=x.l if d==1 else x.h
        tail=min(x.o,x.c)-x.l if d==1 else x.h-max(x.o,x.c)
        body=abs(x.c-x.o)
        if tail<.4*(x.h-x.l) or tail<2*body:continue
        if bar==60:
            if d*(edge-b[i])>0 or d*(x.c-b[i])<=0:continue
            if d*(x.c-x.o)<0:continue
            if d*(x.c-seq[-21].c)<0 and d*(edge-fast[i])>0:continue
            out.append(Signal("hour_band",d,t,edge,b[1-i],b[i]))
            continue
        # Completed swing pivot, intervening rebound, then second test with rejection.
        if d*(x.c-x.o)<0 and body>.10*(x.h-x.l):continue
        if d*(edge-fast[i])>0 and d*(edge-b[i])>0:continue
        piv=seq[-14:-3]
        p=(min if d==1 else max)(range(len(piv)),key=lambda j:piv[j].l if d==1 else piv[j].h)
        if p==0:continue
        level=piv[p].l if d==1 else piv[p].h
        atr=median(v.h-v.l for v in seq[-21:-1])
        if atr<=0 or abs(level-edge)>.75*atr or d*(x.c-level)<=0:continue
        rebound=max(d*((v.h if d==1 else v.l)-level) for v in seq[-14+p+1:-1])
        if rebound<2*atr:continue
        stop=(min if d==1 else max)(level,edge)
        out.append(Signal("swing5",d,t,stop,x.c+5*(x.c-stop),level))
    return out

def is_open(t):
    # UTC proxy. The US opens an hour earlier in September and October.
    dt=datetime.fromtimestamp(t/1000,UTC)
    minute=dt.hour*60+dt.minute
    return any(start<=minute<start+120 for start in (0,480,810 if dt.month in (9,10) else 870))

def feed(root,sym,start,end,alternate=None):
    a=read(root,sym,'1m');f=read(root,sym,'5m');h=read(root,sym,'1H')
    rates={int(k):float(v) for k,v in json.loads((root/(sym+'_rates.json')).read_text()).items()}
    assert set(range(start,end,8*H))<=rates.keys()
    for seq,n in [(a,1),(f,5),(h,60)]:
        assert seq[79].t+n*MIN<=start and seq[-1].t+n*MIN>=end
        if n==1:continue
        for row in seq:
            if not start<=row.t<end:continue
            j=(row.t-a[0].t)//MIN
            trades=[b for b in a[j:j+n] if b.v]
            assert bool(row.v)==bool(trades) and (not trades or row[1:5]==merged(trades))
    freeze=0
    for i in range((start-a[0].t)//MIN,(end-a[0].t)//MIN):
        t=a[i].t
        if abs(a[i-1].c/a[i-2].c-1)>.1:freeze=t+80*H
        if t<freeze or t%(5*MIN) or not a[i].v:continue
        j=(t-f[0].t)//(5*MIN);k=(t-h[0].t)//H
        m=a[i-25:i];ff=f[j-80:j];hh=h[k-80:k]
        assert m[-1].t+MIN==ff[-1].t+5*MIN==t and hh[-1].t+H==t//H*H
        price=a[i].o
        if abs(price/m[-1].c-1)>.01:continue
        state=regime(hh)
        plans=[]
        for s in kim_five(ff):
            if eligible(s.name,s.side,state) and confirms(s,m,ff):
                plans.append((s,('previous',),120 if s.name=='opening' else 60))
        if is_open(t):
            for s in turn(ff,t,5):
                if s.side*(price-s.stop)<=0:continue
                s=s._replace(target=price+5*(price-s.stop))
                confirm=confirms(s,m,ff) and state not in (("down","extended") if s.side==1 else ("up","extended"))
                plans.append((s,('swing5','swing5_confirm') if confirm else ('swing5',),120))
                if confirm:plans.append((s,('swing5_time','joint_new'),30))
        if not t%H:
            for s in turn(hh,t,60):
                confirm=(all(v.v>0 for v in a[i-60:i]) and s.side*(ff[-1].c-ff[-2].c)>0 and ff[-1].v>=median(v.v for v in ff[-21:-1])
                         and s.side*(ff[-1].c-ff[-1].o)>0)
                plans.append((s,('hour_band','hour_confirm','joint_new') if confirm else ('hour_band',),180))
        for s,groups,duration in plans:
            risk=s.side*(price-s.stop)/price
            gain=s.side*(s.target-price)/price
            if not 0<risk<=.02 or gain<max(.0035,(.5 if 'previous' in groups else 1.5)*risk):continue
            limit=min(end,(day(t)+1)*24*H-9*H,t+duration*MIN)
            path=a[i:i+(limit-t)//MIN]
            ex,ratio,carry,why,partial=resolve(s,price,path,False,rates)
            row=dict(t=t,exit=ex,groups=groups,symbol=sym,rule=s.name,side=s.side,state=state,
                       entry=price,stop=s.stop,target=s.target,level=s.level,risk=risk,ratio=ratio,
                       carry=carry,reason=why,partial=partial)

            if alternate:
                row['alternate']=alternate(s,price,path,False,rates)
            yield row

def run(root):
    result={}
    for start,end in [*PERIODS,OCT,EARLY]:
        data=root/('pair_early' if start==EARLY[0] else 'pair_oct' if start==OCT[0] else 'pair_nov' if start==PERIODS[0][0] else 'public_v3')
        events=[]
        for sym in MARKETS:events.extend(feed(data,sym,utc(start),utc(end)))
        events.sort(key=lambda x:(x['t'],x['symbol'],x['rule']))
        result[start]={g:simulate([x for x in events if g in x['groups']]) for g in GROUPS}
        print(start,len(events),flush=True)
    return result
if __name__=='__main__':
    Path(sys.argv[2]).write_text(json.dumps(run(Path(sys.argv[1])),allow_nan=False,indent=1),encoding="utf8")
