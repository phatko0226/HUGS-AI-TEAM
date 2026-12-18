"""Offline comparison. Freeze before inspecting September results."""
import json, sys
from pathlib import Path
from chart_review import feed, MARKETS, EARLY, OCT, PERIODS, utc, simulate, MIN
from pair_report import summary

SEPT=('2026-09-21','2026-10-01')
MODES=('base','half','filtered','filtered_half')
SOURCES=('hour_confirm','swing5_confirm','joint_new')

def half_exit(s,price,path,scale,rates):
    """Keeps the original stop. Stops take priority on ambiguous bars."""
    d=s.side
    level=price+3*(price-s.stop)
    active=d*(s.target-level)>0
    partial=0
    carry=0.
    for i,b in enumerate(path):
        if i and b.t in rates:
            carry+=(1-.5*partial)*d*rates[b.t]*b.o/price
        if not b.v:
            continue
        worst,best=(b.l,b.h) if d==1 else (b.h,b.l)
        if d*(worst-s.stop)<=0:
            px=b.o if d*(b.o-s.stop)<0 else s.stop
            reason='stop'
            break
        if active and d*(best-level)>=0:
            partial=1
        if d*(best-s.target)>=0:
            px=s.target
            reason='target'
            break
    else:
        px=b.c
        reason='time' if b.v else 'stale_mark'
    return b.t,(px+.5*partial*(level-px))/price,carry,reason,partial

def replay(root,dates):
    results={}
    for start,end in dates:
        loc={SEPT[0]:'pair_sept',EARLY[0]:'pair_early',OCT[0]:'pair_oct',
             PERIODS[0][0]:'pair_nov'}.get(start,'public_v3')
        events=[]
        for sym in MARKETS:
            events.extend(feed(root/loc,sym,utc(start),utc(end),alternate=half_exit))
        events.sort(key=lambda x:(x['t'],x['symbol'],x['rule']))
        results[start]={}
        for source in SOURCES:
            for mode in MODES:
                rows=[]
                for x in events:
                    if source not in x['groups']:continue
                    if 'filtered' in mode:
                        # Pre-entry noise floor of two estimated round trips.
                        if x['risk']<.0028:continue
                        if x['state'] in ('extended','unknown', 'down' if x['side']==1 else 'up'):continue
                    r=x.copy()
                    alt=r.pop('alternate')
                    if 'half' in mode:
                        r.update(zip(('exit','ratio','carry','reason','partial'),alt))
                    rows.append(r)
                results[start][source+'_'+mode]=simulate(rows)['trades']
        print(start,flush=True)
    return results

def report(results):
    for key in results[SEPT[0]]:
        rows=[x for t in sorted(results) for x in results[t][key]]
        assert all(a['exit']<b['t'] for a,b in zip(rows,rows[1:]))
        print(key,sum(x['partial'] for x in rows),*[list(round(v,4) for v in summary(z))
              for z in (rows,results[SEPT[0]][key])])

if __name__=='__main__':
    ledger=replay(Path(sys.argv[1]),[EARLY,OCT,*PERIODS,SEPT])
    Path(sys.argv[2]).write_text(json.dumps(ledger,allow_nan=False,indent=1),encoding='utf8')
    report(ledger)
