from refresh_public import get,utc,parse,Path,csv,time,sys
from universe import MARKETS
from concurrent.futures import ThreadPoolExecutor
def collect(s):
    dest=Path(sys.argv[1])/(s+"_1m.csv")
    if dest.exists():return
    start=utc("2026-11-15")
    cursor=end=utc("2026-12-18")
    rows={}
    while cursor>start:
        chunk=get(f"market/history-candles?instId={s}-USDT-SWAP&bar=1m&limit=300&after={cursor}")
        for r in chunk:
            if start<=int(r[0])<end:rows[parse(r).t]=r
        nxt=min(int(r[0]) for r in chunk)
        if nxt>=cursor:raise ValueError("pagination stalled")
        cursor=nxt
        time.sleep(.45)
    assert sorted(rows)==list(range(start,end,60000)),s
    with dest.open('w',newline='') as f:csv.writer(f).writerows(rows[t] for t in sorted(rows))
    print(s,len(rows),flush=True)
if __name__=="__main__":
    with ThreadPoolExecutor(max_workers=2) as pool:list(pool.map(collect,MARKETS))
