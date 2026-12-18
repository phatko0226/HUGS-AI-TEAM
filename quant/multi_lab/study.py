"""Matched comparisons using the existing signal generator and frozen monthly fits."""
import csv,json,math,sys
from collections import Counter
from multi_ai.backtest import (ROOT,VALID,FINAL,START,END,H,month,utc,COINS,
    candidates,dataset,write,wallet,new_day,learn)
from multi_ai.audit import blocks
from .policy import recency,pick,open_paper,advance

OUT=ROOT.parent/'multi_lab'
RATES_START=utc('2026-09-16')
PLANS=['base','P','G','R','H','PGH','PGRH','B','BPGH']

def rates():
    out={}
    for s in COINS:
        for folder in ('pair_sept','pair_oct','pair_early','pair_nov','pair_gap','public_v3'):
            path=ROOT.parent/folder/(s+'_rates.json')
            for stamp,r in json.loads(path.read_text()).items():
                t=int(stamp)
                if RATES_START<=t<END:
                    if t%(8*H) or not math.isfinite(r) or out.get((s,t),r)!=r:raise ValueError(path)
                    out[s,t]=r
        for t in range(RATES_START,END,8*H):assert (s,t) in out
    return out

def trial(data,book,models,start,end,plan,delay=0,stress=False,funding=None,fees_only=False,omit=None,entry_bar=None):
    flags='' if plan=='base' else plan
    fee,carry=(.001,.0004) if stress else (.0007,.0002)
    if fees_only:fee,carry=.0005,0
    w=wallet()
    rows,curve=[],[]
    peak,dd,worst=1,0,0
    queued=None
    for t in range(start,end,H):
        i=(t-START)//H
        new_day(w,t)
        if t in book and not w['pos'] and not w['locked']:
            events=[x for x in book[t][1] if x['sym']!=omit]
            queued=pick(t,events,models[month(t)],rows,flags)
        first_bar=None
        if queued and queued['t']+delay*H==t:
            b=data[queued['sym']][i]
            if entry_bar and b.v:
                b=first_bar=entry_bar(queued['sym'],b)
            if b.v:open_paper(w,dict(queued,t=t),b.o,fee,flags)
            queued=None
        z=w['pos']
        if z:
            b=first_bar or data[z['sym']][i]
            rate=carry if funding is None else z['d']*funding.get((z['sym'],t),0)
            r=advance(w,b,fee,rate,t+H==end,flags)
            if r:rows.append(r)
        peak=max(peak,w['value'])
        dd=max(dd,1-w['value']/peak)
        worst=min(worst,w['value']/w['opening']-1)
        if (t+H)%(24*H)==15*H or t+H==end:curve.append((t+H,w['value']))
    assert not w['pos'] and math.isclose(w['cash'],math.prod(1+r['net'] for r in rows))
    gross=sum(r['realized'] for r in rows)*100
    costs=sum(r['fees'] for r in rows)*100
    funding_pp=sum(r['carry'] for r in rows)*100
    net=(w['cash']-1)*100
    assert abs(net-gross+costs+funding_pp)<1e-8
    losses=-sum(min(0,r['net']) for r in rows)
    stats=dict(n=len(rows),net=net,dd=dd*100,worst_day=worst*100,gross_pp=gross,
        execution_pp=costs,funding_pp=funding_pp,
        pf=sum(max(0,r['net']) for r in rows)/losses if losses else None,
        without_best=100*(math.prod(1+x for x in sorted(r['net'] for r in rows)[:-1])-1))
    return stats,rows,curve

def run(name):
    OUT.mkdir(exist_ok=True,parents=True)
    data=dataset()
    funding=rates()
    book=candidates(data)
    frozen=json.loads((ROOT/'v2.json').read_text())
    history=json.loads((ROOT/'v2_history.json').read_text())
    models={int(t):m for t,m in frozen['experts'].items()}
    assert all(m==learn(history,t) for t,m in models.items())
    recent={t:recency(history,t,m) for t,m in models.items()}
    summary=[]
    trades={}
    curves={}
    cases={'normal':{},'stress':dict(stress=True),'delay':dict(delay=1),
           'delay_stress':dict(delay=1,stress=True),'fees_only':dict(fees_only=True)}
    for period,start,end in [('early',VALID,FINAL),('recent',FINAL,END),('actual_rates',RATES_START,END)]:
        for plan in PLANS:
            options={'signed':dict(funding=funding),'flat':{}} if period=='actual_rates' else dict(cases)
            if period=='recent' and plan in ('G','PGH','PGRH','BPGH'):
                options.update({'omit_'+s:dict(omit=s) for s in COINS})
            for scenario,kw in options.items():
                stats,rows,curve=trial(data,book,recent if 'R' in plan else models,start,end,plan,**kw)
                key='/'.join((period,plan,scenario))
                if scenario=='normal':
                    if plan in ('base','B'):
                        old=frozen['results'][('validation' if period=='early' else period)+'_'+('B' if plan=='B' else 'experts')]
                        assert rows==old['trades'] and stats['net']==old['net']
                    print(key,stats['n'],round(stats['net'],3),round(stats['dd'],3),flush=True)
                    curves[key]=dict(curve=curve,interval=blocks(curve))
                trades[key]=rows
                summary.append(dict(period=period,plan=plan,scenario=scenario,**stats))
    write(OUT/(name+'.json'),dict(summary=summary,curves=curves,trades=trades))
    with (OUT/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(summary[0]))
        w.writeheader()
        w.writerows(summary)

if __name__=='__main__':run(sys.argv[1])
