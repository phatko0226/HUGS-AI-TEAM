"""Additional frozen hourly test on five continuous crypto markets only."""
from gap_data import read_page,ThreadPoolExecutor,parse,csv,STEP
from screen_hour import (turn,regime,levels,resolve,rejection_exit,MODES,simulate,summary,
                         MIN,H,utc,day,median,read,Path,json,sys)
from setups import Bar

START,END=map(utc,('2026-06-01','2026-08-30'))
YEAR=tuple(map(utc,('2025-06-01','2026-06-01')))
COINS=('BTC','ETH','SOL','XRP','DOGE')

def window(root,sym,bar,start,end,online):
    loc=root/str(end)
    loc.mkdir(exist_ok=True)
    file=loc/(sym+'_'+bar+'.csv')
    if online and not file.exists():
        rows={}
        cursor=end
        while cursor>start:
            page=read_page(f'market/history-candles?instId={sym}-USDT-SWAP&bar={bar}&limit=300&after={cursor}')
            for r in page:
                if start<=int(r[0])<end:rows[parse(r).t]=r
            prev=min(int(r[0]) for r in page)
            assert prev<cursor
            cursor=prev
        assert sorted(rows)==list(range(start,end,STEP[bar]))
        with file.open('w',newline='') as f:csv.writer(f).writerows(rows[t] for t in sorted(rows))
    bars=read(loc,sym,bar)
    assert bars[0].t==start and bars[-1].t+STEP[bar]==end
    return bars

def five(a):
    assert len(a)==5
    return Bar(a[0].t,a[0].o,max(x.h for x in a),min(x.l for x in a),a[-1].c,sum(x.v for x in a))

def extra(root,sym,online):
    h=window(root,sym,'1H',START-80*H,END,online)
    rows=[]
    for k in range(80,len(h)):
        t=h[k].t
        hh=h[k-80:k]
        for s in turn(hh,t,60):
            d=s.side
            if any(abs(x.c/y.c-1)>.1 for x,y in zip(hh[1:],hh)):continue
            stop=min(END,t+3*H,(day(t)+1)*24*H-9*H)
            a=window(root,sym,'1m',t-200*MIN,stop,online)
            if not all(b.v for b in a[140:201]):continue
            assert hour_ohlc(a[140:200])==hh[-1][1:5]
            f=[five(a[i:i+5]) for i in range(95,200,5)]
            price=a[200].o
            if abs(price/a[199].c-1)>.01:continue
            if (d*(f[-1].c-f[-2].c)<=0 or d*(f[-1].c-f[-1].o)<=0
                    or f[-1].v<median(v.v for v in f[:-1])):continue
            risk=d*(price-s.stop)/price
            if not 0<risk<=.02 or d*(s.target-price)/price<max(.0035,1.5*risk):continue
            rates={u:d*.001 for u in range(t+H,stop,H)}
            state=regime(hh)
            vw=levels(a[:200])[-1]
            for mode in MODES:
                if mode in ('directional','combined') and state not in ('down' if d==1 else 'up','extended'):continue
                outcome=(rejection_exit(s._replace(level=vw),price,a[200:],rates)
                         if mode in ('rejection','combined') else resolve(s,price,a[200:],False,rates))
                ex,ratio,carry,why,partial=outcome
                rows.append(dict(t=t,exit=ex,mode=mode,symbol=sym,rule=s.name,side=d,state=state,
                                 entry=price,stop=s.stop,target=s.target,level=vw,risk=risk,
                                 ratio=ratio,carry=carry,reason=why,partial=partial,estimated=True))
    print(sym,len(rows),flush=True)
    return rows

def hour_ohlc(a):
    return a[0].o,max(x.h for x in a),min(x.l for x in a),a[-1].c

if __name__=='__main__':
    if '--year' in sys.argv:START,END=YEAR
    root=Path(sys.argv[1])
    dest=root/'hour_extra'
    dest.mkdir(exist_ok=True)
    with ThreadPoolExecutor(3) as pool:
        rows=[x for part in pool.map(lambda sym:extra(dest,sym,'--fetch' in sys.argv),COINS) for x in part]
    rows.sort(key=lambda x:(x['t'],x['symbol']))
    data={g:simulate([x for x in rows if x['mode']==g])['trades'] for g in MODES}
    for g,r in data.items():print(g,summary(r))
    (root/sys.argv[2]).write_text(json.dumps(data,allow_nan=False),encoding='utf8')
