"""Reprice decisions on actual minute bars, excluding all pre-entry extremes."""
import json,sys,csv
from concurrent.futures import ThreadPoolExecutor
from gap_data import read_page
from setups import Bar,parse
from .study import OUT,ROOT,H,VALID,FINAL,END,trial,dataset,candidates,write

CACHE=OUT/'minutes'
MODES=('base','G','PGH','B')
M=60000

def fetch(pair):
    s,t=pair
    path=CACHE/f'{s}_{t}.json'
    if not path.exists():
        rows=read_page(f'market/history-candles?instId={s}-USDT-SWAP&bar=1m&after={t+H}&limit=60')
        if sorted(int(r[0]) for r in rows)!=list(range(t,t+H,M)):raise ValueError(pair)
        write(path,sorted(rows,key=lambda r:int(r[0])))
    bars=[parse(r) for r in json.loads(path.read_text())]
    assert [b.t for b in bars]==list(range(t,t+H,M))
    return bars

def warm():
    CACHE.mkdir(exist_ok=True)
    trades=json.loads((OUT/'compare.json').read_text())['trades']
    pairs=sorted({(r['sym'],r['t']) for k,v in trades.items()
                  if k.split('/')[1] in MODES and k.endswith('/normal') for r in v})
    with ThreadPoolExecutor(3) as pool:
        for i,_ in enumerate(pool.map(fetch,pairs)):
            if i%100==0:print(i,len(pairs),flush=True)

def partial(s,b,delay):
    a=fetch((s,b.t))
    active=[u for u in a if u.v]
    actual=[active[0].o,max(u.h for u in active),min(u.l for u in active),active[-1].c]
    if actual!=list(b[1:5]):raise ValueError((s,b,actual))
    tail=[u for u in a[delay:] if u.v]
    if not tail or not a[delay].v:return b._replace(v=0)
    return Bar(b.t,tail[0].o,max(u.h for u in tail),min(u.l for u in tail),
               tail[-1].c,sum(u.v for u in tail))

def run():
    data=dataset()
    book=candidates(data)
    models={int(k):v for k,v in json.loads((ROOT/'v2.json').read_text())['experts'].items()}
    summary=[]
    for period,start,end in [('early',VALID,FINAL),('recent',FINAL,END)]:
        for mode in MODES:
            for delay in (1,5,15):
                for stress in (False,True):
                    r,rows,_=trial(data,book,models,start,end,mode,stress=stress,
                                   entry_bar=lambda s,b:partial(s,b,delay))
                    summary.append(dict(period=period,plan=mode,minutes=delay,stress=stress,**r))
                    print(period,mode,delay,stress,r['n'],round(r['net'],3),flush=True)
    with (OUT/'latency.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(summary[0]))
        w.writeheader()
        w.writerows(summary)

if __name__=='__main__':
    if '--warm' in sys.argv:warm()
    run()
