"""Offline, frozen two-channel comparison, November/December 2026. Python 3.11+."""
import csv,json,sys,hashlib,statistics
from pathlib import Path
from collections import defaultdict
from datetime import datetime, UTC
from universe import MARKETS
from portfolio import read,utc,day
from context_signals import MIN,kim_five,minute_rules,regime,eligible,quality
from setups import Signal,detect
from context_replay import merged
H=60*MIN
PERIODS=[('2026-11-01','2026-11-15'),('2026-11-17','2026-12-01'),
         ('2026-12-01','2026-12-04'),('2026-12-04','2026-12-16'),('2026-12-16','2026-12-18')]
KIM={'band','opening','quarter'}
BUL={'reaction','scalp','wick'}

def box(f):
    # Nov/Dec standard time. Completed 14:00-15:00 UTC box, next two hours only.
    t=f[-1].t+5*MIN
    if datetime.fromtimestamp(t/1000,UTC).weekday()>4:return []
    offset=(t%86400000-15*H)//(5*MIN)
    if not 1<=offset<=24:return []
    frame=f[-12-offset:-offset]
    top=max(b.h for b in frame)
    low=min(b.l for b in frame)
    mid=(top+low)/2
    x=f[-1]
    if x.v<=0 or top<=low or x.h<=x.l:return []
    out=[]
    for d in (1,-1):
        edge=x.l if d==1 else x.h
        tail=min(x.c,x.o)-x.l if d==1 else x.h-max(x.c,x.o)
        if tail<.40*(x.h-x.l):continue
        boundary=top if d==1 else low
        opposite=low if d==1 else top
        path=f[-offset:-1] if offset>1 else []
        past=[i for i,z in enumerate(path) if d*(z.c-boundary)>0]
        if past:
            since=path[past[0]+1:]
            if (all(d*(z.c-boundary)>0 for z in since)
                    and not any(z.l<=boundary<=z.h for z in since)
                    and d*(edge-boundary)<=0<d*(x.c-boundary)):
                out.append(Signal("box_break",d,t,edge,x.c+2*(x.c-edge),boundary))
        elif (all(low<=z.c<=top for z in path) and d*(edge-opposite)<=0
              and d*(x.c-opposite)>0 and d*(mid-x.c)>0):
            out.append(Signal("box_fade",d,t,edge,mid,opposite))
    return out

def confirms(s,m,f):
    d=s.side
    v=statistics.median(b.v for b in m[-25:-5])
    if v<=0:return False
    for b in m[-5:]:
        if b.v<1.5*v or b.h<=b.l:continue
        extreme=b.l==f[-1].l if d==1 else b.h==f[-1].h
        wick=min(b.o,b.c)-b.l if d==1 else b.h-max(b.o,b.c)
        if extreme and wick>=.4*(b.h-b.l) and d*(m[-1].c-b.o)>0:return True
    return False

def resolve(signal,price,path,scale,rates):
    d=signal.side
    stop=signal.stop
    risk=abs(price-stop)
    left=1.
    proceeds=carry=0.
    partial=0
    for i,b in enumerate(path):
        if i and b.t in rates:carry+=left*d*rates[b.t]*b.o/price
        if not b.v:continue
        extreme=b.l if d==1 else b.h
        best=b.h if d==1 else b.l
        if d*(extreme-stop)<=0:
            px=b.o if d*(b.o-stop)<0 else stop
            reason="stop"
            break
        if d*(best-signal.target)>=0:
            if scale and not partial and d*(signal.target-price)>risk:
                proceeds=.25*(price+d*risk)
                left=.75
                partial=1
            px=signal.target
            reason="target"
            break
        if scale:
            if not partial and d*(best-price)>=risk:
                proceeds=.25*(price+d*risk)
                left=.75
                partial=1
            elif partial and d*(b.c-b.o)<0 and i+1<len(path) and path[i+1].v>0:
                # Close-confirmed counter candle, next open. A gap may be worse.
                b=path[i+1]
                if b.t in rates:carry+=left*d*rates[b.t]*b.o/price
                px=b.o
                reason="reversal"
                break
    else:
        px=path[-1].c
        b=path[-1]
        reason="time" if b.v>0 else "stale_mark"
    return b.t,(proceeds+left*px)/price,carry,reason,partial

def build(root,sym,start,end):
    a=read(root,sym,"1m")
    f=read(root,sym,"5m")
    h=read(root,sym,"1H")
    rates={int(k):float(v) for k,v in json.loads((root/(sym+"_rates.json")).read_text()).items()}
    assert set(range(start,end,8*H))<=rates.keys()
    assert a[25].t<=start and a[-1].t+MIN>=end
    assert h[79].t+H<=start and f[79].t+5*MIN<=start
    for seq,n in [(f,5),(h,60)]:
        for r in seq:
            if not start<=r.t<end:continue
            j=(r.t-a[0].t)//MIN
            tr=[b for b in a[j:j+n] if b.v]
            assert bool(tr)==bool(r.v) and (not tr or merged(tr)==r[1:5])
    freeze=0
    for i in range((start-a[0].t)//MIN,(end-a[0].t)//MIN):
        t=a[i].t
        if abs(a[i-1].c/a[i-2].c-1)>.10:freeze=t+80*H
        if t<freeze:continue
        m=a[i-25:i]
        j=(t-f[0].t)//(5*MIN)
        ff=f[j-80:j]
        k=(t-h[0].t)//H
        hh=h[k-80:k]
        signals=minute_rules(m[-22:],ff)
        if t%(5*MIN)==0:
            signals+=detect(ff,'5m')+kim_five(ff)+box(ff)
        if not signals:continue
        state=regime(hh)
        if not a[i].v or abs(a[i].o/m[-1].c-1)>.01:continue
        price=a[i].o
        for s in signals:
            assert t==s.end
            risk=s.side*(price-s.stop)/price
            gain=s.side*(s.target-price)/price
            if not 0<risk<=.02 or gain<max(.0035,.5*risk):continue
            if s.name.startswith('box_'):
                groups=['box']
            elif eligible(s.name,s.side,state):
                groups=['kim' if s.name in KIM else 'bul']
                if s.name in ('opening','band') and confirms(s,m,ff):groups.append('joint')
            else:continue
            if s.name in ('opening','band','box_fade','box_break') and confirms(s,m,ff):
                groups.append('joint_plus')
            duration={'quarter':10,'opening':120,'band':60,'box_fade':60,'box_break':60}.get(s.name,30)
            limit=min(end,(day(t)+1)*24*H-9*H,t+duration*MIN)
            path=a[i:i+(limit-t)//MIN]
            for scale in (False,True):
                targets=[g+'_scale' if scale else g for g in groups if not scale or g in ('bul','joint','joint_plus')]
                if not targets:continue
                ex,ratio,carry,why,partial=resolve(s,price,path,scale,rates)
                yield dict(groups=targets,t=t,exit=ex,symbol=sym,side=s.side,rule=s.name,risk=risk,
                    entry=price,stop=s.stop,target=s.target,ratio=ratio,carry=carry,reason=why,partial=partial,state=state)

def simulate(rows):
    eq=peak=1.
    dd=0.
    today=busy=-1
    logs=[]
    day_returns={}
    signs=defaultdict(set)
    for x in rows:signs[x['t'],x['symbol']].add(x['side'])
    for r in rows:
        t=r['t']
        if t<=busy or len(signs[t,r['symbol']])>1:continue
        if day(t)!=today:
            today=day(t)
            opening=eq
        budget=min(eq*.0025,eq-.991*opening)
        if budget<.0005*eq:continue
        weight=min(.25,budget/eq/(r['risk']+.003))
        if weight<.01:continue
        gross=weight*r['side']*(r['ratio']-1)
        funding=weight*r['carry']
        cost=weight*.0007*(1+r['ratio'])
        ret=gross-funding-cost
        eq*=1+ret
        busy=r['exit']
        assert day(busy)==today
        peak=max(peak,eq)
        dd=max(dd,1-eq/peak)
        day_returns[today]=eq/opening-1
        logs.append(dict(**r,weight=weight,gross=gross,cost=cost,funding=funding,net=ret))
    def compounded(bp):
        val=1.
        for x in logs:val*=1+x["gross"]-x["funding"]-x["cost"]*bp/7
        return 100*(val-1) if logs else None
    return dict(n=len(logs),wins=sum(x['net']>0 for x in logs),net=compounded(7),no_fee=compounded(0),
                stress=compounded(10),dd=100*dd if logs else None,worst=100*min(day_returns.values()) if logs else None,
                stale=sum(x['reason']=='stale_mark' for x in logs),trades=logs)

def run(root):
    result={}
    for start,end in PERIODS:
        data=root/('pair_nov' if start=='2026-11-01' else 'public_v3')
        events=[]
        for s in MARKETS:events.extend(build(data,s,utc(start),utc(end)))
        events.sort(key=lambda x:(x['t'],x['symbol'],x['rule']))
        result[start]={}
        for group in ('kim','bul','bul_scale','joint','joint_scale','box','joint_plus','joint_plus_scale'):
            rows=[x for x in events if group in x['groups']]
            for side in (0,1,-1):
                result[start][group+str(side)]=simulate([x for x in rows if not side or x['side']==side])
        print(start,len(events),flush=True)
    return result

if __name__=='__main__':
    Path(sys.argv[2]).write_text(json.dumps(run(Path(sys.argv[1])),allow_nan=False,indent=1),encoding='utf8')
