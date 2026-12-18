from refresh_public import get,utc,STEP,parse,Path,csv,json,time,sys
EXTRA=("DOGE","SOXL","SNDK","SPCX","TSLL","ANTHROPIC","NVDA")
def collect(dest,s):
    inst=s+"-USDT-SWAP"
    end=utc("2026-12-18")
    rates=get(f"public/funding-rate-history?instId={inst}&limit=100")
    (dest/(s+"_rates.json")).write_text(json.dumps({int(r["fundingTime"]):float(r.get("realizedRate") or r["fundingRate"]) for r in rates if r["instId"]==inst}))
    for b,step in STEP.items():
        if b not in ("5m","1H"):continue
        path=dest/(s+"_"+b+".csv")
        if path.exists(): continue
        start=utc("2026-11-15" if b=="5m" else "2026-10-25")
        rows={}
        cursor=end
        while cursor>start:
            chunk=get(f"market/history-candles?instId={inst}&bar={b}&limit=100&after={cursor}")
            if not chunk:break
            for r in chunk:
                if start<=int(r[0])<end:rows[parse(r).t]=r
            nxt=min(int(r[0]) for r in chunk)
            if nxt>=cursor:raise ValueError("pagination")
            cursor=nxt
            time.sleep(.09)
        with path.open("w",newline="") as f:csv.writer(f).writerows(rows[k] for k in sorted(rows))
        print(s,b,len(rows),(end-start)//step,flush=True)
if __name__=="__main__":
    for s in EXTRA:
        try:collect(Path(sys.argv[1]),s)
        except Exception as e:print(s,str(e),flush=True)
