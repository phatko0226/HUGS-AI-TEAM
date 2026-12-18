"""Local OKX replay. No orders. Each symbol/setup/side has independent capital."""
import csv, json, sys, datetime as dt
from pathlib import Path
from setups import parse, detect, SOURCES, STEP
from observe import SYMBOLS

def utc(s):
    return int(dt.datetime.fromisoformat(s).replace(tzinfo=dt.UTC).timestamp()*1000)

PERIODS={"1H":["2026-01-01","2026-09-01","2026-12-04","2026-12-16"],
         "5m":["2026-11-16","2026-12-01","2026-12-04","2026-12-16"]}

def size(s,price,guard):
    risk=s.side*(price-s.stop)
    reward=s.side*(s.target-price)
    if min(risk,reward)<=0:return 0
    if guard and (risk/price<.0035 or reward<1.5*risk or risk/price>.02):return 0
    return min(.25,.0025*price/risk)

def close(s,path):
    for b in path:
        if (b.l<=s.stop if s.side==1 else b.h>=s.stop):
            return b.t,(min if s.side==1 else max)(b.o,s.stop),"stop"
        if (b.h>=s.target if s.side==1 else b.l<=s.target):
            return b.t,s.target,"target"
    return path[-1].t,path[-1].c,"timeout"

def stats(trades,cost):
    eq=peak=1.
    dd=wins=0
    for t in trades:
        ratio=t["exit"]/t["entry"]
        change=t["size"]*(t["side"]*(ratio-1)-cost*.0001*(1+ratio))
        wins+=change>0
        eq*=1+change
        peak=max(eq,peak)
        dd=max(dd,1-eq/peak)
    return {"n":len(trades),"wins":wins,"net":round((eq-1)*100,5) if trades else None,
            "dd":round(dd*100,5) if trades else None}

def events(rows,bar):
    for i in range(80,len(rows)):
        sig=detect(rows[i-80:i],bar)
        if len({s.side for s in sig})>1:continue
        for s in sig:
            assert rows[i].t==s.end
            yield i,s

def main(root,dest):
    result=[]
    for symbol in SYMBOLS:
        for bar,dates in PERIODS.items():
            with (root/(symbol+"_"+bar+".csv")).open(encoding="utf-8-sig") as f:
                a=[parse(x) for x in csv.reader(f)]
            step=STEP[bar]
            assert a[0].t%step==0 and all(y.t-x.t==step for x,y in zip(a,a[1:]))
            assert a[79].t<utc(dates[0]) and a[-1].t+step>=utc(dates[-1])
            candidates=list(events(a,bar))
            for name,ref in SOURCES.items():
                if ref[0]!=bar:continue
                for d in (1,-1):
                    for guard in (False,True):
                        for start,end in zip(dates,dates[1:]):
                            lo,hi=utc(start),utc(end)
                            busy=-1
                            trades=[]
                            for i,s in candidates:
                                if s.name!=name or s.side!=d or not lo<=s.end<hi or s.end<=busy:continue
                                price=a[i].o
                                fraction=size(s,price,guard)
                                if not fraction:continue
                                limit=6 if bar=="5m" else 12
                                path=[x for x in a[i:i+limit] if x.t<hi]
                                busy,px,why=close(s,path)
                                if why=="timeout" and len(path)<limit:why="period_end"
                                trades.append(dict(**s._asdict(),entry=price,exit=px,size=fraction,reason=why,exit_bar=busy))
                            result.append(dict(symbol=symbol,name=name,side=d,guard=guard,start=start,end=end,
                                costs={b:stats(trades,b) for b in [0,7,10]},trades=trades))
    dest.write_text(json.dumps(dict(sources=SOURCES,periods=PERIODS,series=result,funding=None),
                               ensure_ascii=False,indent=1,allow_nan=False),encoding="utf8")

if __name__=="__main__":main(Path(sys.argv[1]),Path(sys.argv[2]))
