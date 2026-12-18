"""Extend a local dataset to a fixed UTC cut. Only OKX public routes."""
from compare import utc, SYMBOLS, STEP, parse
from pathlib import Path
import csv,json,subprocess,sys,time
def get(route):
    for i in range(4):
        try:
            obj=json.loads(subprocess.check_output(["curl","-q","-fsS","--max-time","12","https://www.okx.com/api/v5/"+route]))
            if obj["code"]=="0":return obj["data"]
        except (ValueError,subprocess.SubprocessError):pass
        time.sleep(i+1)
    raise RuntimeError(route)

def refresh(root,dest):
    dest.mkdir(exist_ok=True)
    end=utc("2026-12-18")
    for s in SYMBOLS:
        inst=s+"-USDT-SWAP"
        for bar,step in STEP.items():
            if bar not in ("1H","5m"):continue
            name=s+"_"+bar+".csv"
            with (root/name).open(encoding="utf-8-sig") as f: rows=list(csv.reader(f))
            t=parse(rows[-1]).t+step
            extra={}
            cursor=end
            while cursor>t:
                chunk=get(f"market/history-candles?instId={inst}&bar={bar}&limit=100&after={cursor}")
                for r in chunk:
                    if t<=int(r[0])<end:extra[parse(r).t]=r
                nxt=min(int(r[0]) for r in chunk)
                if nxt>=cursor:raise ValueError("pagination")
                cursor=nxt
            rows.extend(extra[x] for x in range(t,end,step))
            with (dest/name).open("w",newline="") as f:csv.writer(f).writerows(rows)
        funding=get(f"public/funding-rate-history?instId={inst}&limit=100")
        rates={int(r["fundingTime"]):float(r.get("realizedRate") or r["fundingRate"]) for r in funding if r["instId"]==inst}
        (dest/(s+"_rates.json")).write_text(json.dumps(rates))
        print(s,len(rates),min(rates),max(rates),flush=True)
if __name__=="__main__":refresh(Path(sys.argv[1]),Path(sys.argv[2]))
