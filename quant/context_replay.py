"""Replays the same closed frames as the public scanner. Uses minute paths and estimated funding."""
from portfolio import DATES,MARKETS,read,quarters,simulate,utc,Path,sys,json,close,size,SOURCES
from context_signals import decide,joint,quality,regime,PAIR,REFS,MIN
from bisect import bisect_right
from collections import defaultdict

NAMES=tuple(SOURCES)+tuple(REFS)
def merged(a):
    return a[0].o,max(x.h for x in a),min(x.l for x in a),a[-1].c
def build(root,symbol):
    minute=read(root,symbol,"1m")
    five=read(root,symbol,"5m")
    hour=read(root,symbol,"1H")
    q=quarters(five)
    start,end=utc(DATES[0]),utc(DATES[-1])
    rates={int(t):float(r) for t,r in json.loads((root/(symbol+"_rates.json")).read_text()).items()}
    stamps=sorted(rates)
    assert stamps[0]<=start and stamps[-1]>=end-8*3600000
    assert all(y-x<=8*3600000 for x,y in zip(stamps,stamps[1:]))
    # Quarantine discontinuities in a research dataset, not usable as a predictive signal.
    breaks=[y.t for x,y in zip(minute,minute[1:]) if abs(y.c/x.c-1)>.10]
    for a,n in ((five,5),(q,15),(hour,60)):
        assert a[79].t+n*MIN<=start and a[-1].t+n*MIN==end
        for row in a:
            if row.t<start:continue
            j=(row.t-minute[0].t)//MIN
            actual=[v for v in minute[j:j+n] if v.v>0]
            if bool(actual)!=bool(row.v) or (actual and merged(actual)!=row[1:5]):raise ValueError((symbol,row.t,n,"OHLC mismatch"))
    assert minute[0].t+22*MIN<=start and minute[-1].t+MIN==end
    for i in range((start-minute[0].t)//MIN,len(minute)):
        t=minute[i].t
        if any(b<t<=b+80*60*MIN for b in breaks):continue
        def frames(a,n):
            index=(t-a[0].t)//(n*MIN)
            return a[index-80:index]
        m=minute[i-22:i]
        f=frames(five,5)
        h=frames(hour,60)
        sigs=decide(m,f,frames(q,15),h)
        if not sigs:continue
        state=regime(h)
        for s in sigs:
            assert s.end==t
            if minute[i].v==0 or abs(minute[i].o/m[-1].c-1)>.01:continue  # no opening trade to fill
            entry=minute[i].o
            base=size(s,entry,False)
            if not base:continue
            # Flatten by KST midnight. Reserve an extra 10bp at the account level.
            stop_time=min(next(utc(date) for date in DATES if utc(date)>t),
                          ((t+9*3600000)//86400000+1)*86400000-9*3600000)
            limit={"quarter":10,"reaction":30,"scalp":30,"wick":30,"opening":120,"band":60}.get(s.name,720)
            path=[v for v in minute[i:i+min(limit,(stop_time-t)//MIN)] if v.v>0]
            ex,p,why=close(s,path)
            if why=="timeout" and t+limit*MIN>stop_time:why="boundary"
            # Diagnostic scaling alternative, same stop and target before any reduction.
            scaled=p
            if s.name in ("reaction","scalp","wick"):
                first=entry+s.side*abs(entry-s.stop)
                for candle in path:
                    if candle.t>=ex:break
                    if (candle.h>=first if s.side>0 else candle.l<=first):
                        scaled=.25*first+.75*p
                        break
            funding=sum(s.side*rates[u]*minute[(u-minute[0].t)//MIN].o/entry
                        for u in stamps[bisect_right(stamps,t):bisect_right(stamps,ex)])
            guard,selective=quality(s,m,f,state,entry)
            yield dict(joint=joint(s,m,f,state,entry),selective=selective,**s._asdict(),symbol=symbol,scaled_exit=scaled,state=state,entry=entry,exit=p,exit_bar=ex,why=why,
                       funding=funding,guarded=guard,size=base,conflict=len({v.side for v in sigs})>1)

def report(rows,markets):
    results=[]
    rows.sort(key=lambda x:(x['end'],x['symbol'],x['name']))
    for start,end in zip(DATES,DATES[1:]):
        data=[x for x in rows if utc(start)<=x['end']<utc(end)]
        for name in (*NAMES,"pair","all","pair_select","all_select","pair_scaled","pair_joint"):
            for d in ((1,-1) if name in NAMES else (0,)):
                if d:pool=[x for x in data if x["name"]==name and x["side"]==d]
                else:
                    pool=[x for x in data if name.startswith("all") or x["name"] in PAIR]
                    signs=defaultdict(set)
                    for x in pool:signs[x["end"],x["symbol"]].add(x["side"])
                    pool=[x for x in pool if len(signs[x["end"],x["symbol"]])==1 and (name.startswith("pair") or not x["conflict"])]
                if name=="pair_joint":pool=[x for x in pool if x['joint']]
                if name=="pair_scaled":pool=[dict(x,exit=x["scaled_exit"]) for x in pool]
                if name.endswith("_select"): pool=[x for x in pool if x["selective"]]
                for g in ((True,) if name.endswith(("_select","_joint")) else (False,True)):
                    results.append(dict(start=start,end=end,name=name,side=d,guard=g,
                        costs={c:simulate(pool,g,c,c==7) for c in (0,7,10)}))
    return dict(markets=markets,dates=DATES,sources={**SOURCES,**REFS},series=results)

if __name__=="__main__":
    root=Path(sys.argv[1])
    markets=tuple(sys.argv[3:]) or MARKETS
    events=[]
    for sym in markets:
        events.extend(build(root,sym))
        print(sym,len(events),flush=True)
    Path(sys.argv[2]).write_text(json.dumps(report(events,markets),allow_nan=False,indent=1),encoding="utf8")
