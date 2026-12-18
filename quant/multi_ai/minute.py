"""Nested diagnosis on B entries only. No post-entry data used in confirmation."""
import json
import numpy as np
from duo_rules import ema
from .audit import export
from .history import H,ROOT,parse,ThreadPoolExecutor,read_page

def check(r):
    t,s=r['t'],r['sym']
    path=ROOT/'minute'/f'{s}_{t}.json'
    if not path.exists():
        rows=read_page(f'market/history-candles?instId={s}-USDT-SWAP&bar=1m&limit=300&after={t}')
        data={int(x[0]):x for x in rows}
        if not all(i in data for i in range(t-200*60000,t,60000)):
            return dict(t=t,sym=s,confirmed='missing',pp=r['net']*r['at_entry']*100)
        path.write_text(json.dumps([data[i] for i in range(t-200*60000,t,60000)]))
    a=list(map(parse,json.loads(path.read_text())))
    assert [b.t for b in a]==list(range(t-200*60000,t,60000))
    c=np.array([b.c for b in a])
    v=np.array([b.v for b in a])
    d=r['d']
    confirm='missing'
    if min(v)>0:
        vw=np.average(c[-100:],weights=v[-100:])
        e=ema(c,25)
        confirm=str(bool(d*(c[-1]-vw)>0 and d*(c[-1]-e[-1])>0 and d*(e[-1]-e[-6])>0))
    return dict(t=t,sym=s,confirmed=confirm,pp=r['net']*r['at_entry']*100)

if __name__=='__main__':
    (ROOT/'minute').mkdir(exist_ok=True)
    results=json.loads((ROOT/'v2.json').read_text())['results']
    rows=[]
    for key in ['validation_experts','recent_experts']:
        with ThreadPoolExecutor(3) as pool:
            out=list(pool.map(check,[r for r in results[key]['trades'] if r['rule'].startswith('B')]))
        rows.extend(dict(period=key,**r) for r in out)
        for state in ['True','False','missing']:
            group=[r for r in out if r['confirmed']==state]
            print(key,state,len(group),sum(r['pp'] for r in group))
    export('minute.csv',rows)
