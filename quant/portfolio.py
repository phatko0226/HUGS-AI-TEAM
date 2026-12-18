"""Single shared account replay. KST day, one position at a time, three cost scenarios."""
from compare import utc,events,close,size,STEP,SOURCES,parse,dt,sys,Path,csv,json
from universe import MARKETS
from setups import Bar
from collections import Counter,defaultdict

DATES=["2026-11-17","2026-12-01","2026-12-04","2026-12-16","2026-12-18"]
NAMES=tuple(SOURCES)
def day(t):return (t+9*3600000)//86400000

def read(root,sym,bar):
    with (root/(sym+"_"+bar+".csv")).open(encoding="utf-8-sig") as f:
        rows=[parse(x) for x in csv.reader(f)]
    step=STEP[bar]
    if not rows or rows[0].t%step or any(y.t-x.t!=step for x,y in zip(rows,rows[1:])):
        raise ValueError("discontinuous "+sym+" "+bar)
    return rows

def quarters(a):
    result=[]
    for i in range(len(a)-2):
        x,y,z=a[i:i+3]
        if x.t%STEP["15m"]==0:
            traded=[r for r in (x,y,z) if r.v>0] or [z]
            result.append(Bar(x.t,traded[0].o,max(r.h for r in traded),min(r.l for r in traded),traded[-1].c,x.v+y.v+z.v))
    return result

def candidates(root,sym):
    five=read(root,sym,"5m")
    hour=read(root,sym,"1H")
    q=quarters(five)
    start,end=utc(DATES[0]),utc(DATES[-1])
    assert five[79].t<start and hour[79].t<start and five[-1].t+STEP["5m"]==end==hour[-1].t+STEP["1H"]
    px={x.t:x for x in five}
    rates={int(k):v for k,v in json.loads((root/(sym+"_rates.json")).read_text()).items()}
    times=sorted(rates)
    assert times[0]<=start and times[-1]>=end-8*3600000 and max(y-x for x,y in zip(times,times[1:]))<=8*3600000
    for bar,a in [("5m",five),("15m",q),("1H",hour)]:
        for _,sig in events(a,bar):
            t=sig.end
            if t<start or t>=end or (bar=="15m" and sig.name=="flip"):continue
            cutoff=next(utc(d) for d in DATES if utc(d)>t)
            limit=min(t+STEP[bar]*(6 if bar=="5m" else 12),cutoff)
            path=[px[u] for u in range(t,limit,STEP["5m"])]
            entry=px[t].o
            base=size(sig,entry,False)
            if not base:continue
            ex,p,why=close(sig,path)
            if why=="timeout" and limit==cutoff:why="boundary"
            funding=sum(sig.side*rate*px[u].o/entry for u,rate in rates.items() if t<u<=ex)
            risk=abs(entry-sig.stop)/entry
            rr=abs(sig.target-entry)/entry/risk
            # Pattern targets are structural. Avoid forcing the 2R exit used for scalps.
            guarded=(risk<=.02 and abs(sig.target/entry-1)>=.0035 and
                     (rr>=.5 if sig.name in ("abc","triangle") else risk>=.0035))
            yield dict(**sig._asdict(),symbol=sym,bar=bar,entry=entry,exit=p,exit_bar=ex,
                       why=why,funding=funding,guarded=guarded,size=base)

def simulate(pool,guard,cost=7,details=False):
    eq=peak=1.
    dd=0
    today=busy=-1
    ledger=[]

    for x in pool:
        t=x["end"]
        if t<=busy:continue
        if day(t)!=today:
            today=day(t)
            opening=eq
        if guard and not x["guarded"]:continue
        ratio=x["exit"]/x["entry"]
        risk=abs(x["stop"]/x["entry"]-1)
        reserve=risk+.002+.001
        budget=min(.0025*eq,eq-.991*opening)
        frac=min(x['size'],max(0,budget)/eq/reserve)
        if frac<.01 or budget<.0005*eq:continue
        change=frac*(x["side"]*(ratio-1)-cost*.0001*(1+ratio)-x["funding"])
        eq*=1+change
        peak=max(peak,eq)
        dd=max(dd,1-eq/peak)
        ledger.append(dict(**x,weight=frac,pct=100*change,equity=eq))
        busy=x["exit_bar"]
    stats=dict(n=len(ledger),wins=sum(x["pct"]>0 for x in ledger),
               net=round(100*(eq-1),5) if ledger else None,dd=round(100*dd,5) if ledger else None)
    if details:stats["trades"]=ledger
    return stats

def run(root,output,markets=MARKETS):
    allrows=[]
    for sym in markets:
        allrows.extend(candidates(root,sym))
    allrows.sort(key=lambda x:(x["end"],x["symbol"],x["name"],x["bar"]))
    result=[]
    for start,end in zip(DATES,DATES[1:]):
        pool=[x for x in allrows if utc(start)<=x["end"]<utc(end)]
        sides=defaultdict(set)
        for x in pool:sides[x["end"],x["symbol"]].add(x["side"])
        for name in (*NAMES,"all"):
            for side in ((1,-1) if name!="all" else (0,)):
                if name=="all":
                    rows=[x for x in pool if len(sides[x["end"],x["symbol"]])==1]
                else:rows=[x for x in pool if x["name"]==name and x["side"]==side]
                for guard in (False,True):
                    result.append(dict(start=start,end=end,name=name,side=side,guard=guard,
                        costs={b:simulate(rows,guard,b,b==7) for b in (0,7,10)}))
    output.write_text(json.dumps(dict(markets=markets,sources=SOURCES,periods=DATES,series=result),
                                 indent=1,allow_nan=False),encoding="utf8")
if __name__=="__main__":run(Path(sys.argv[1]),Path(sys.argv[2]),tuple(sys.argv[3:]) or MARKETS)
