"""Check the two offline runs and export local trade ledgers."""
import csv,json,sys,hashlib
from datetime import datetime,UTC,timedelta
from pathlib import Path
from screen_replay import DEV,TEST,utc,summary,H,MIN
from screen_extra import START,END,YEAR
from portfolio import day

def audit(root):
    table=[]
    ledger=[]
    for run in ('screen_dev','screen_test','hour_dev','hour_test','extra_test','year_test'):
        raw=(root/(run+'.json')).read_bytes()
        repeat=run.replace('_dev','')+'_repeat.json'
        assert raw==(root/repeat).read_bytes(),run
        digest=hashlib.sha256(raw).hexdigest()
        periods=[(utc(a),utc(b)) for (a,b),_ in (DEV if 'dev' in run else TEST)]
        if run=='extra_test':periods=[(START,END)]
        if run=='year_test':periods=[YEAR]
        for mode,rows in json.loads(raw).items():
            last=-1
            daily={}
            for x in rows:
                t=x['t']
                assert last<t<=x['exit'] and day(t)==day(x['exit'])
                assert any(a<=t<=x['exit']<b for a,b in periods)
                if run.startswith('screen'):
                    assert t//H==x['exit']//H and x['carry']==0
                    assert x['exit']-t<30*MIN
                assert x['side'] in (-1,1)
                assert 0<x['weight']<=.25 and x['risk']*x['weight']<=.00250001
                assert abs(x['net']-(x['gross']-x['funding']-x['cost']))<1e-10
                assert abs(x['cost']-.0007*(1+x['ratio'])*x['weight'])<1e-10
                daily[day(t)]=daily.get(day(t),1)*(1+x['net'])
                last=x['exit']
                assert x['symbol'].isalnum()
                def local_time(t):
                    return (datetime.fromtimestamp(t/1000,UTC)+timedelta(hours=9)).strftime('%Y-%m-%d %H:%M')
                ledger.append([run,mode,local_time(t),local_time(last),x['symbol'],
                               'LONG' if x['side']==1 else 'SHORT',x['entry'],x['stop'],x['target'],
                               x['ratio']*x['entry'],x['reason'],x['partial'],x['weight'],
                               100*x['gross'],100*x['cost'],100*x['funding'],100*x['net']])
            metrics=summary(rows)
            worst=(min(daily.values(),default=1)-1)*100
            without=summary(sorted_by_time_without_best(rows))[3]
            table.append([run,mode,*metrics,worst,without,digest])
            print(run,mode,*(round(x,5) for x in metrics),round(worst,5),round(without,5),
                  'long/short',*[sum(x['side']==d for x in rows) for d in (1,-1)])
    with (root/'chart_screen_trades.csv').open('w',newline='',encoding='utf-8-sig') as f:
        csv.writer(f).writerows([['sample','mode','entry_KST','exit_bar_KST','symbol','side','entry',
                                  'stop','target','avg_exit','reason','partial','weight',
                                  'gross_pct','cost_pct','funding_pct','net_pct'],*ledger])
    with (root/'chart_screen_metrics.csv').open('w',newline='',encoding='utf-8-sig') as f:
        csv.writer(f).writerows([['sample','mode','count','wins','before_cost_pct','net_pct',
                                  'stress_pct','dd_pct','stale','worst_day_pct','without_best_pct','sha256'],*table])

def sorted_by_time_without_best(rows):
    if not rows:return []
    best=max(rows,key=lambda r:r['net'])
    return [x for x in rows if x is not best]

if __name__=='__main__':audit(Path(sys.argv[1]))
