"""Public 4H history for offline research only."""
from gap_data import read_page,ThreadPoolExecutor,parse,csv,utc,Path,sys
COINS=('BTC','ETH','SOL','XRP','DOGE')
STEP=14400000
START=utc('2021-04-01')
END=utc('2026-12-18')
def fetch(pair):
    root,s=pair
    dest=root/(s+'_4H.csv')
    if dest.exists():return
    data={}
    cur=END
    while cur>START:
        page=read_page(f'market/history-candles?instId={s}-USDT-SWAP&bar=4H&limit=300&after={cur}')
        for row in page:
            if START<=int(row[0])<END:data[parse(row).t]=row
        prev=min(int(row[0]) for row in page)
        assert prev<cur
        cur=prev
    assert sorted(data)==list(range(START,END,STEP)),s
    tmp=dest.with_suffix('.tmp')
    with tmp.open('w',newline='') as f:csv.writer(f).writerows(data[t] for t in sorted(data))
    tmp.replace(dest)
    print(s,len(data),flush=True)
if __name__=='__main__':
    root=Path(sys.argv[1])
    root.mkdir(exist_ok=True)
    with ThreadPoolExecutor(3) as pool:list(pool.map(fetch,[(root,s) for s in COINS]))
