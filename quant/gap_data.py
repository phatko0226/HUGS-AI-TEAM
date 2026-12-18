"""Populate fixed November gap and earlier holdout from public endpoints only."""
from refresh_public import get,utc,parse,Path,csv,json,STEP,time,sys
from universe import MARKETS
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
lock=Lock()
last=0
def read_page(url):
    global last
    with lock:
        time.sleep(max(0,last+.215-time.monotonic()))
        last=time.monotonic()
    return get(url)

def download(s):
    dest=Path(sys.argv[1])
    early=dest.name=="pair_blind"
    end=utc("2026-09-20" if early else "2026-11-17")
    inst=s+"-USDT-SWAP"
    fp=dest/(s+"_rates.json")
    if not early and not fp.exists():
        a=read_page(f"public/funding-rate-history?instId={inst}&limit=100&after={end}")
        fp.write_text(json.dumps({int(r['fundingTime']):float(r.get('realizedRate') or r['fundingRate']) for r in a if r['instId']==inst}))
    for b in ('1H','5m','1m'):
        start=utc(('2026-09-06' if b=='1H' else '2026-09-09') if early else '2026-11-11' if b=='1H' else '2026-11-14')
        file=dest/(s+'_'+b+'.csv')
        if file.exists():continue
        data={}
        cursor=end
        while cursor>start:
            page=read_page(f'market/history-candles?instId={inst}&bar={b}&limit=300&after={cursor}')
            for r in page:
                if start<=int(r[0])<end:data[parse(r).t]=r
            prev=min(int(r[0]) for r in page)
            if prev>=cursor:raise ValueError('stuck')
            cursor=prev
        assert sorted(data)==list(range(start,end,STEP[b]))
        with file.open('w',newline='') as f:csv.writer(f).writerows(data[t] for t in sorted(data))
    print(s,flush=True)

if __name__=='__main__':
    Path(sys.argv[1]).mkdir(exist_ok=True)
    with ThreadPoolExecutor(3) as pool:list(pool.map(download,MARKETS))
