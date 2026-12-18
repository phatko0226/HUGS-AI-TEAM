from .sessions import OUT,ROOT,COINS,M,sessions
from gap_data import read_page,ThreadPoolExecutor
from setups import parse
from multi_ai.backtest import write
import csv,json

def grab(item):
    day,start,end,s=item
    path=OUT/'may'/(day+'_'+s+'.json')
    if path.exists():return
    rows={}
    cursor=end
    while cursor>start-210*M:
        page=read_page(f'market/history-candles?instId={s}-USDT-SWAP&bar=1m&limit=300&after={cursor}')
        for r in page:rows[parse(r).t]=r
        nxt=min(rows)
        if nxt>=cursor:raise ValueError('pagination')
        cursor=nxt
    write(path,[rows[t] for t in range(start-210*M,end,M)])

RWA=('SOXL','SNDK','SPCX','TSLL','ANTHROPIC','NVDA')
ALL=COINS+RWA

def load(may):
    if may:
        for day,start,end in sessions('2026-05-01','2026-05-31'):
            yield day,start,end,{s:list(map(parse,json.loads((OUT/'may'/(day+'_'+s+'.json')).read_text()))) for s in COINS}
        return
    data={}
    for s in ALL:
        data[s]={}
        for folder in ('pair_sept','pair_early','pair_oct','pair_nov','pair_gap','public_v3'):
            with (ROOT.parent/folder/(s+'_1m.csv')).open(encoding='utf-8-sig') as f:
                for b in map(parse,csv.reader(f)):
                    if data[s].setdefault(b.t,b)!=b:raise ValueError('data conflict')
    for day,start,end in sessions('2026-09-21','2026-12-17',True):
        yield day,start,end,{s:[data[s][t] for t in range(start-210*M,end,M)] for s in (COINS if end-start>600*M else ALL)}

if __name__=='__main__':
    (OUT/'may').mkdir(exist_ok=True,parents=True)
    with ThreadPoolExecutor(3) as pool:list(pool.map(grab,[(d,a,b,s) for d,a,b in sessions('2026-05-01','2026-05-31') for s in COINS]))
