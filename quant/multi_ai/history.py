from pathlib import Path
from trend_data import COINS,START,END,utc
from gap_data import read_page,ThreadPoolExecutor,parse,csv
ROOT=Path(__file__).resolve().parents[3]/"verify"/"multi_ai_v1"
H=3600000
def fetch(s):
    dest=ROOT/(s+'_1H.csv')
    if dest.exists():return
    data={}
    cursor=END
    while cursor>START:
        page=read_page(f'market/history-candles?instId={s}-USDT-SWAP&bar=1H&limit=300&after={cursor}')
        for r in page:
            if START<=int(r[0])<END:data[parse(r).t]=r
        prev=min(int(r[0]) for r in page)
        if prev>=cursor:raise ValueError('pagination')
        cursor=prev
    if sorted(data)!=list(range(START,END,H)):raise ValueError(s)
    tmp=dest.with_suffix('.tmp')
    with tmp.open('w',newline='') as f:csv.writer(f).writerows(data[t] for t in sorted(data))
    tmp.replace(dest)
    print(s,len(data),flush=True)
if __name__=='__main__':
    ROOT.mkdir(exist_ok=True,parents=True)
    with ThreadPoolExecutor(3) as pool:list(pool.map(fetch,COINS))
