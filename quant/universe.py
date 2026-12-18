"""Public data only. The USDT swaps below are derivatives, not equity ownership."""
import json, subprocess, time
from setups import STEP,snapshot
from observe import ENDPOINT, SYMBOLS
from extra_history import EXTRA
MARKETS=SYMBOLS+EXTRA

def instrument(symbol):
    if symbol not in MARKETS:raise ValueError("outside allowlist")
    return symbol+"-USDT-SWAP"

def fetch(symbol,bar):
    if bar not in STEP:raise ValueError("bar")
    url=f"{ENDPOINT}?instId={instrument(symbol)}&bar={bar}&limit=110"
    response=json.loads(subprocess.check_output(["curl","-q","-fsS","--proto","=https","--max-time","9",url]))
    if response["code"]!="0":raise ValueError("public data unavailable")
    return response["data"]

def scan(symbol,now,read=fetch):
    from setups import confirmed
    from context_signals import decide,regime,quality
    instrument(symbol)
    try:
        frames={b:confirmed(read(symbol,b),b,now) for b in STEP}
        m,f,q,h=(frames[b] for b in ("1m","5m","15m","1H"))
        for seq,step in ((f,5),(q,15),(h,60)):
            for row in seq:
                if row.t<m[0].t:continue
                interval=[v for v in m if row.t<=v.t<row.t+step*60000]
                if len(interval)!=step:return {"action":"HOLD","reason":"missing"}
                interval=[b for b in interval if b.v>0]
                if not interval and not row.v:continue
                if not interval or (interval[0].o,max(z.h for z in interval),
                        min(z.l for z in interval),interval[-1].c)!=row[1:5]:
                    return {"action":"HOLD","reason":"inconsistent"}
        if any(abs(x.c/y.c-1)>.10 for x,y in zip(h,h[1:])):return {"action":"HOLD","reason":"price_gap"}
        signals=decide(m[-22:],f,q,h)
        state=regime(h)
        if len({s.side for s in signals})>1:
            return {"action":"HOLD","reason":"conflict"}
        candidates=[s._asdict() for s in signals if quality(s,m[-22:],f,state,m[-1].c)[1]]
        return dict(action="WATCH" if candidates else "HOLD",state=state,signals=candidates,
                    symbol=symbol,asof=m[-1].t+60000)
    except (ValueError,TypeError,IndexError,KeyError,ArithmeticError,OSError,subprocess.SubprocessError):
        return {"action":"HOLD","reason":"invalid_or_missing"}

if __name__=="__main__":
    for symbol in MARKETS:
        print(symbol,scan(symbol,int(time.time()*1000)))
