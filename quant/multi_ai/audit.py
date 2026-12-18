"""Check frozen replays, reproduce monthly fits, export attribution and uncertainty."""
import csv,json
from math import prod,isclose
from hashlib import sha256
import numpy as np
from .backtest import ROOT,learn,month,route,dataset,candidates,START,H,write

def export(name,rows):
    with (ROOT/name).open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

def blocks(curve):
    # Circular moving blocks preserve local serial dependence. Descriptive only.
    levels=np.array([1]+[v for t,v in curve])
    series=np.diff(np.log(levels))
    n=len(series)
    rng=np.random.default_rng(413)
    starts=rng.integers(n,size=(5000,(n+13)//14))
    idx=(starts[:,:,None]+np.arange(14))%n
    sims=np.expm1(series[idx.reshape(5000,-1)[:,:n]].sum(axis=1))*100
    return np.percentile(sims,[2.5,97.5]).tolist()

def audit():
    frozen={}
    for suffix in ['.json','_history.json','_labels.json']:
        a,b=[sha256((ROOT/(name+suffix)).read_bytes()).hexdigest() for name in ('v2','repeat')]
        assert a==b
        frozen[suffix]=a
    data=dataset()
    obj=json.loads((ROOT/'v2.json').read_text())
    history=json.loads((ROOT/'v2_history.json').read_text())
    for t,m in obj['experts'].items():assert m==learn(history,int(t)) and m['last']<int(t)
    summary=[]
    trades=[]
    breakdown=[]
    for key,r in obj['results'].items():
        rows=r['trades']
        assert all(a['exit']<b['t'] for a,b in zip(rows,rows[1:]))
        assert isclose(prod(1+x['net'] for x in rows),1+r['net']/100,abs_tol=1e-10)
        summary.append(dict(policy=key,**{k:v for k,v in r.items() if not isinstance(v,(list,dict))}))
        if not key.endswith('_experts'):continue
        trades.extend(dict(period=key,**x) for x in rows)
        for x in rows[::20]+rows[-1:]:
            t=x['t']
            i=(t-START)//H
            prefix={s:a[:i] for s,a in data.items()}
            _,events=candidates(prefix,True)[t]
            pick,_=route(events,obj['experts'][str(month(t))])
            assert (pick['rule'],pick['sym'],pick['d'],pick['sl'],pick['tp'])==(
                x['rule'],x['sym'],x['d'],x['initial'],x['target'])
        print(key,'bootstrap',blocks(r['curve']))
        for field in ['family','state','d','sym','rule']:
            groups={}
            for x in rows:
                g=x['rule'][0] if field=='family' else x[field]
                groups.setdefault(g,[]).append(x)
            for g,sub in groups.items():
                contrib=sum(x['at_entry']*x['net'] for x in sub)*100
                breakdown.append(dict(period=key,field=field,group=g,n=len(sub),contribution_pp=contrib))
                if field in ('family','d','state'):print(field,g,len(sub),round(contrib,4))
    export('summary.csv',summary)
    export('attribution.csv',breakdown)
    export('paper_trades.csv',trades)
    write(ROOT/'verified.json',frozen)

if __name__=='__main__':audit()
