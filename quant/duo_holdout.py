"""A separate early period for the three contracts with sufficient history."""
from duo_data import OUT,ThreadPoolExecutor,COINS,utc
from gap_data import read_page,parse,csv
T=14400000
FIRST=utc('2020-05-01')
BEGIN=utc('2020-07-01')
LAST=utc('2021-04-01')
def history(sym):
    p=OUT/('early_'+sym+'.csv')
    if p.exists():return
    cursor=LAST
    data={}
    while cursor>FIRST:
        page=read_page(f'market/history-candles?instId={sym}-USDT-SWAP&bar=4H&limit=300&after={cursor}')
        for r in page:
            if FIRST<=int(r[0])<LAST:data[parse(r).t]=r
        prev=min(int(r[0]) for r in page)
        assert prev<cursor
        cursor=prev
    assert sorted(data)==list(range(FIRST,LAST,T))
    with p.open('w',newline='') as f:csv.writer(f).writerows(data[t] for t in sorted(data))
    print(sym,len(data),flush=True)
if __name__=='__main__':
    with ThreadPoolExecutor(3) as pool:list(pool.map(history,[s for s in COINS if s not in ('SOL','DOGE')]))
