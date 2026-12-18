"""Accounting checks and sensitivity by independent rule set."""
from duo_final import *
from duo_holdout import FIRST,LAST,BEGIN,parse
from duo_data import Path
from math import prod
from portfolio import day
from pair_report import summary

def matched(root,name,second):
    raw=(root/(name+'.json')).read_bytes()
    assert raw==(root/(second+'.json')).read_bytes()
    return json.loads(raw)

def marked(a,first,r):
    eq=peak=1.
    dd=worst=0.
    for x in r:
        s=x['symbol']
        start=(x['t']-first)//STEP
        end=(x['exit']-first)//STEP
        fund=0.
        left=1.
        bank=0.
        for i in range(start,end):
            b=a[s][i]
            if i>start and b.t%(2*STEP)==0:fund+=left*.0002*b.o/x['entry']
            best=b.h if x['side']==1 else b.l
            if b.v and x['partial'] and left==1 and x['side']*(best-x['target'])>=0:
                left=.5
                bank=.5*x['target']
            ratio=(bank+left*b.c)/x['entry']
            mark=eq*(1+x['weight']*(x['side']*(ratio-1)-.0007*(1+ratio)-fund))
            peak=max(peak,mark)
            dd=max(dd,1-mark/peak)
        eq*=1+net(x)
        peak=max(peak,eq)
        dd=max(dd,1-eq/peak)
    assert abs((eq-1)*100-stats(r)[0])<.00001
    return round(dd*100,5)

def main():
    table=[]
    entries=[]
    def save(tag,key,r,is_swing,market=None,first=None):
        last=-1
        for x in r:
            assert last<x['t']<=x['exit'] and x['side'] in (1,-1)
            assert x['rule'][0]==key[0] and 0<x['weight']<=.25
            assert x['side']*(x['entry']-x['stop'])>0 and x['side']*(x['target']-x['entry'])>0
            assert x['weight']*abs(x['entry']-x['stop'])/x['entry']<=.00250001
            if not is_swing:assert day(x['t'])==day(x['exit'])
            last=x['exit']
            ratio=x['price']/x['entry'] if is_swing else x['ratio']
            turnover=x['weight']*(1+ratio)
            gross=x['weight']*x['side']*(ratio-1)
            funding=x['fund']*.0002 if is_swing else x['funding']
            ret=net(x) if is_swing else x['net']
            assert abs(gross-funding-.0007*turnover-ret)<1e-10
            iso=lambda t:datetime.fromtimestamp(t/1000,UTC).isoformat()
            entries.append([tag,key,iso(x['t']),iso(last),x['rule'],x['symbol'],x['side'],x['entry'],
                            x['stop'],x['target'],x['entry']*ratio,x['reason'],int(x['partial']),
                            x['weight'],gross*100,.05*turnover,.02*turnover,funding*100,ret*100])
        if is_swing:
            n,w,g,c,z,dd,stress,drop=report(r)
            mark=marked(market,first,r)
            severe=stats(r,10,6)[0]
            stale=0
        else:
            n,w,_,z,stress,dd,stale=summary(r)
            g,c=[100*(prod(1+x['gross']-bp*x['cost']/7 for x in r)-1) for bp in (0,7)]
            drop=summary(sorted(r,key=lambda x:x['net'])[:-1])[3]
            severe=mark=''
        table.append([tag,key,n,w,g,c,z,dd,mark,stress,severe,drop,stale])
    for tag in ('dev','test','equity'):
        for prefix in ('','select_'):
            name=prefix+tag
            for key,r in matched(OUT,name,name+'_repeat').items():save(name,key,r,False)
    data=load(OUT.parent/'trend_full')
    for tag in ('dev','back','fresh'):
        first=START
        if tag=='fresh':
            first=FIRST
            data={}
            for s in ('BTC','ETH','XRP'):
                with (OUT/('early_'+s+'.csv')).open() as f:data[s]=[parse(r) for r in csv.reader(f)]
        if tag!='fresh':
            for key,r in matched(OUT,'swing_'+tag+'_v1','swing_'+tag+'_repeat').items():
                save('swing_'+tag,key,r,True,data,first)
        for key,r in matched(OUT,'locked_'+tag+'_v1','locked_'+tag+'_repeat').items():
            save('locked_'+tag,key,r,True,data,first)
    with (OUT/'summary.csv').open('w',newline='') as f:
        csv.writer(f).writerows([['sample','variant','trades','wins','gross_pct','after_fee_slip_pct',
          'net_pct','exit_dd_pct','close_dd_pct','stress_pct','severe_pct','without_best_pct','stale'],*table])
    with (OUT/'ledger.csv').open('w',newline='') as f:
        csv.writer(f).writerows([['sample','variant','entry_utc','exit_bar_utc','setup','symbol','side',
          'entry','stop','target','avg_exit','reason','partial','weight','gross_pct','fees_pct',
          'slip_pct','carry_pct','net_pct'],*entries])
    print(len(table),len(entries))
if __name__=='__main__':main()
