"""Replay local confirmed OKX hourly exports. No network or account access."""
from pathlib import Path
from contextlib import closing
import bisect
import csv
import datetime as dt
import json
import sqlite3
import sys
import observe
from research import capture, mock_order, MODEL, H

def utc(day):
    return int(dt.datetime.fromisoformat(day).replace(tzinfo=dt.timezone.utc).timestamp()*1000)


def load(path):
    with path.open(encoding="utf-8-sig",newline="") as f:
        rows=list(csv.reader(f))
    for i,r in enumerate(rows):
        t=int(r[0])
        if t%H or (i and t!=int(rows[i-1][0])+H) or r[8]!="1":
            raise ValueError("incomplete hourly history")
        if i%101==100 or i==len(rows)-1:
            observe.measure(rows[i-100:i+1],"1H",t+H)
    return rows


def group4(rows):
    out=[]
    for i,r in enumerate(rows):
        if int(r[0])%(4*H) or i+4>len(rows):
            continue
        block=rows[i:i+4]
        out.append([r[0],r[1],str(max(float(x[2]) for x in block)),
                    str(min(float(x[3]) for x in block)),block[-1][4],
                    *[str(sum(float(x[j]) for x in block)) for j in (5,6,7)],"1"])
    return out


def exit_at(order, path):
    first=None
    def finish(t,px,reason):
        if first is not None:
            px=MODEL["partial"]*first+(1-MODEL["partial"])*px
        return int(t),px,reason
    for r in path:
        _,op,hi,lo,cl=map(float,r[:5])
        # Stops take precedence on ambiguous bars, including gap losses.
        stop=order["stop"] if first is None else order["entry"]
        if lo<=stop:
            return finish(r[0],min(op,stop),"stop" if first is None else "half_then_be")
        if first is None and "first" in order and hi>=order["first"]:
            first=order["first"]
            # Unknown OHLC order: assume a return to entry after touching first.
            if lo<=order["entry"]:
                return finish(r[0],order["entry"],"half_then_be_ambiguous")
        if hi>=order["target"]:
            return finish(r[0],order["target"],"target")
    return finish(path[-1][0],float(path[-1][4]),"timeout" if first is None else "half_timeout")


def replay(symbol, rows, start, end):
    four=group4(rows)
    ends=[int(r[0])+4*H for r in four]
    busy=-1
    trades=[]
    with closing(sqlite3.connect(":memory:")) as db:
        for i in range(408,len(rows)):
            t=int(rows[i][0])
            if t<start or t>=end or t<=busy:
                continue
            if float(rows[i-2][4])<=max(float(r[2]) for r in rows[i-22:i-2]):
                continue
            j=bisect.bisect_right(ends,t)
            feed={"1H":rows[i-110:i],"4H":four[max(0,j-110):j]}
            result=capture(db,symbol,t,lambda s,b:feed[b])
            order=mock_order(result,float(rows[i][1]),t)
            if not order:
                continue
            path=[r for r in rows[i:i+MODEL["timeout_hours"]] if int(r[0])<end]
            busy,price,why=exit_at(order,path)
            if why.endswith("timeout") and len(path)<MODEL["timeout_hours"]:
                why=why.replace("timeout","period_end")
            trades.append(dict(symbol=symbol,time=t,exit_hour=busy,exit=price,
                               reason=why,decision=result["reason"],level=result["level"],**order))
    return trades


def stats(trades,fee_bp,slip_bp):
    equity=peak=1.
    dd=0.
    wins=0
    for r in trades:
        ratio=r["exit"]/r["entry"]
        change=r["fraction"]*(ratio-1-(fee_bp+slip_bp)*.0001*(1+ratio))
        equity*=1+change
        wins+=change>0
        peak=max(equity,peak)
        dd=max(dd,1-equity/peak)
    return dict(n=len(trades),wins=wins,fee_bp_side=fee_bp,slippage_bp_side=slip_bp,
                funding=None,return_pct=100*(equity-1) if trades else None,
                closed_trade_drawdown_pct=100*dd if trades else None)


if __name__=="__main__":
    root=Path(sys.argv[1])
    output={"exit":"size-weighted mean; stop first, conservative ambiguous bars","model":MODEL,"series":{}}
    for symbol in observe.SYMBOLS:
        rows=load(root/(symbol+"_1H.csv"))
        output["series"][symbol]=[]
        for start,end in [("2026-01-01","2026-09-01"),("2026-09-01","2026-11-28"),
                          ("2026-11-28","2026-12-16")]:
            if int(rows[0][0])+408*H>utc(start) or int(rows[-1][0])+H<utc(end):
                raise ValueError("period not covered")
            trades=replay(symbol,rows,utc(start),utc(end))
            output["series"][symbol].append(dict(start=start,end_exclusive=end,
                scenarios=[stats(trades,f,s) for f,s in [(0,0),(5,2),(5,5)]],trades=trades))
    Path(sys.argv[2]).write_text(json.dumps(output,ensure_ascii=False,indent=2,allow_nan=False),encoding="utf8")
