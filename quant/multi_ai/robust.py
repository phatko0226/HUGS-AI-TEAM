"""Matched stress test of the forward delay and the B-only benchmark."""
import json
from .backtest import ROOT, dataset, candidates, VALID, FINAL, END, replay
from .audit import export
if __name__=='__main__':
    data=dataset()
    book=candidates(data)
    models={int(t):m for t,m in json.loads((ROOT/'v2.json').read_text())['experts'].items()}
    rows=[]
    for sample,start,end in [('validation',VALID,FINAL),('recent',FINAL,END)]:
        for strategy in ('experts','B'):
            for delay in (0,1):
                for stress in (False,True):
                    kw=dict(fee=.001,funding=.0004) if stress else {}
                    r=replay(data,book,models,start,end,strategy,delay=delay,**kw)
                    rows.append(dict(sample=sample,strategy=strategy,delay=delay,stress=stress,
                        **{k:r[k] for k in ('n','net','pf','dd','worst','without_best')}))
                    print(sample,strategy,delay,stress,r['n'],round(r['net'],3),round(r['dd'],3))
    export('robust.csv',rows)
