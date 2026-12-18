"""Offline only. Same trade and KST day limits as pair_validation."""
import json,sys
from pathlib import Path
from chart_review import EARLY,OCT,PERIODS,MARKETS,utc,MIN,simulate,resolve,read
from half_review import SEPT
from pair_report import summary
from screen_signals import candidates,squeeze,levels

DEV=[(SEPT,'pair_sept'),(EARLY,'pair_early'),(OCT,'pair_oct'),
     (PERIODS[0],'pair_nov')]+[(p,'public_v3') for p in PERIODS[1:]]
TEST=[(('2026-09-10','2026-09-20'),'pair_blind'),(('2026-11-15','2026-11-17'),'pair_gap')]
PRIMARY='selective'
GROUPS=['flush','retest','squeeze','all','selective','scale']
H=60*MIN

def signals(a,i):
    if i<200 or a[i-1].t+MIN!=a[i].t:raise ValueError('warmup or gap')
    history=a[i-200:i]
    yield from candidates(history,a[i].t)
    yield from squeeze(history,a[i].t)

def events(root,sym,start,end):
    a=read(root,sym,'1m')
    assert a[199].t<start and a[-1].t+MIN>=end
    freeze=0
    empty=-1
    for i in range(1,(end-a[0].t)//MIN):
        t=a[i].t
        if not a[i-1].v:empty=i-1
        if i>1 and abs(a[i-1].c/a[i-2].c-1)>.1:freeze=t+80*H
        # No funding boundary. Flat by the close of minute 58.
        if t<max(start,freeze) or i-empty<=60 or not 1<=t%H//MIN<=54:continue
        if not a[i].v:continue  # next open must exist, no threshold on size
        price=a[i].o
        if abs(price/a[i-1].c-1)>.01:continue
        for s in signals(a,i):
            d=s.side
            risk=d*(price-s.stop)/price
            gain=d*(s.target-price)/price
            if not 0<risk<=.02 or gain<max(.0035,1.5*risk):continue
            path=a[i:i+min(30,59-t%H//MIN)]
            assert path[-1].t//H==t//H
            _,_,_,_,slow,vw=levels(a[i-200:i])
            select=(risk>=.0028 and gain>=.006 and
                    (s.name=='flush' or d*(price-vw)>0 and d*(vw-slow)>0))
            for scale in ([False,True] if select else [False]):
                groups=['scale'] if scale else [s.name,'all']+(['selective'] if select else [])
                ex,ratio,carry,why,partial=resolve(s,price,path,scale,{})
                yield dict(t=t,exit=ex,groups=groups,symbol=sym,rule=s.name,side=d,
                           entry=price,stop=s.stop,target=s.target,level=s.level,risk=risk,
                           ratio=ratio,carry=carry,reason=why,partial=partial)

def run(root,periods):
    result={}
    for (start,end),loc in periods:
        rows=[]
        for sym in MARKETS:
            rows.extend(events(root/loc,sym,utc(start),utc(end)))
        rows.sort(key=lambda x:(x['t'],x['symbol'],x['rule']))
        result[start]={g:[x for x in rows if g in x['groups']] for g in GROUPS}
        print(start,len(rows),flush=True)
    # Carry KST budgets across adjacent UTC file boundaries.
    return {g:simulate([x for date in sorted(result) for x in result[date][g]])['trades']
            for g in GROUPS}

if __name__=='__main__':
    root=Path(sys.argv[1])
    mode=sys.argv[2]
    data=run(root,{'dev':DEV,'test':TEST}[mode])
    for g,rows in data.items():
        print(g,[round(x,5) for x in summary(rows)])
    (root/sys.argv[3]).write_text(json.dumps(data,allow_nan=False),encoding='utf8')
