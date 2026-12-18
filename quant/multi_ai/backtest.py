"""Chronological monthly refits. All returns are normalized paper equity."""
import csv,json,sys
from collections import Counter
from datetime import datetime,UTC
from math import prod
from pathlib import Path
from portfolio import read
from .history import H,COINS,ROOT,START,END,utc
from .opportunities import candidates,vector,FAMILIES
from .paper import wallet,enter,step,new_day
from .router import choose,fit
from .experts import route,learn

VALID=utc('2023-01-01')
FINAL=utc('2025-06-01')

def dataset():
    data={s:read(ROOT,s,'1H') for s in COINS}
    for s,a in data.items():
        if a[0].t!=START or a[-1].t+H!=END:raise ValueError(s)
    return data

def month(t):
    dt=datetime.fromtimestamp(t/1000,UTC)
    return int(datetime(dt.year,dt.month,1,tzinfo=UTC).timestamp()*1000)

def outcomes(data,book):
    labels=[]
    for t,(_,xs) in book.items():
        i=(t-START)//H
        for x in xs:
            a=data[x['sym']]
            if i>=len(a) or not a[i].v:continue
            w=wallet()
            new_day(w,t)
            if not enter(w,x,a[i].o):continue
            for b in a[i:i+125]:
                trade=step(w,b)
                if trade:
                    scale=trade['units']*abs(trade['initial']-trade['price'])
                    labels.append((trade['exit'],vector(x),trade['net']/scale))
                    break
    return labels

def replay(data,book,models,start,end,policy='ai',fee=.0007,funding=.0002,delay=0,omit=None):
    w=wallet()
    rows=[]
    peak=1.
    dd=0.
    worst=0.
    reasons=Counter()
    curve=[]
    pending=None
    for i in range((start-START)//H,(end-START)//H):
        t=START+i*H
        new_day(w,t)
        if t in book:
            state,xs=book[t]
            if w['pos']:reasons['holding']+=1
            elif w['locked']:reasons['locked']+=1
            else:
                pool=[u for u in xs if u['sym']!=omit]
                m=models.get(month(t))
                x,reason=route(pool,m) if policy=='experts' else choose(pool,policy,m)
                reasons[reason]+=1
                if x:pending=x
        if pending and pending['t']+delay*H==t:
            b=data[pending['sym']][i]
            if not b.v or not enter(w,dict(pending,t=t),b.o,fee):reasons['invalid_open']+=1
            pending=None
        if w['pos']:
            trade=step(w,data[w['pos']['sym']][i],fee,funding,t+H==end)
            if trade:rows.append(trade)
        peak=max(peak,w['value'])
        dd=max(dd,1-w['value']/peak)
        worst=min(worst,w['value']/w['opening']-1)
        if (t+H)%(24*H)==15*H or t+H==end:curve.append((t+H,w['value']))
    if w['pos']:raise ValueError('unpriced end')
    pos=sum(max(r['net'],0) for r in rows)
    neg=-sum(min(r['net'],0) for r in rows)
    cut=sorted(r['net'] for r in rows)[:-1]
    return dict(n=len(rows),wins=sum(r['net']>0 for r in rows),net=100*(w['cash']-1),
                pf=pos/neg if neg else None,dd=dd*100,worst=worst*100,
                without_best=100*(prod(1+x for x in cut)-1),decisions=dict(reasons),
                families=dict(Counter(x['rule'][0] for x in rows)),trades=rows,curve=curve)

def write(path,obj):
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj,allow_nan=False,separators=(',',':')),encoding='utf8')
    tmp.replace(path)

def run(name):
    data=dataset()
    book=candidates(data)
    print('signals',Counter(x['rule'] for _,xs in book.values() for x in xs),flush=True)
    labels=outcomes(data,book)
    models={t:fit(labels,t) for t in sorted({month(t) for t in book if t>=VALID})}
    assert all(m and m['last']<m['cut'] for m in models.values())
    history=[r for k in FAMILIES for r in replay(data,book,{},START,END,k)['trades']
             if r['reason']!='sample_end']
    experts={t:learn(history,t) for t in models}
    results={}
    for sample,start,end in [('validation',VALID,FINAL),('recent',FINAL,END)]:
        plans={k:dict(policy=k) for k in ('ai','rules','all',*FAMILIES)}
        plans.update(stress=dict(fee=.001,funding=.0004),late=dict(delay=1),gross=dict(fee=0,funding=0))
        plans.update({'no_'+s:dict(omit=s) for s in COINS})
        plans.update(experts=dict(policy='experts'))
        for key in ('stress','late','gross',*('no_'+s for s in COINS)):
            plans['experts_'+key]=dict(policy='experts',**plans[key])
        for key,kw in plans.items():
            r=replay(data,book,experts if key.startswith('experts') else models,start,end,**kw)
            results[sample+'_'+key]=r
            print(sample,key,r['n'],*[round(r[f] or 0,4) for f in ('net','pf','dd','worst','without_best')],r['families'] if key=='ai' else '',flush=True)
    write(ROOT/(name+'.json'),dict(models=models,experts=experts,results=results))
    write(ROOT/(name+'_labels.json'),labels)
    write(ROOT/(name+'_history.json'),history)

if __name__=='__main__':run(sys.argv[1])
