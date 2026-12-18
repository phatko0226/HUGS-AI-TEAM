"""Save full results, including failed assumptions. No live actions."""
from trend_risk import *
from random import Random
from math import log,exp

def interval(curve):
    # Nonoverlapping 30-day blocks. Descriptive, ignores model selection.
    blocks=[log(curve[i]/curve[i-180]) for i in range(180,len(curve),180)]
    rng=Random(20261218)
    samples=sorted(100*(exp(sum(rng.choices(blocks,k=len(blocks))))-1) for _ in range(5000))
    return [round(samples[i],3) for i in (125,4874)]

def prior(root):
    out=[]
    for name,mode in [('screen_dev','all'),('screen_dev','scale'),('screen_test','scale'),('year_test','combined')]:
        rows=json.loads((root/(name+'.json')).read_text())[mode]
        for group,part in [('total',rows),('crypto',[x for x in rows if x['symbol'] in COINS]),
                           ('long',[x for x in rows if x['side']==1]),('short',[x for x in rows if x['side']==-1])]:
            def ret(bp):
                return 100*(prod(1+x['gross']-x['cost']*bp/7 for x in part)-1)
            out.append([name,mode,group,len(part),ret(0),ret(5),ret(7),
                        100*(prod(1+x['net'] for x in part)-1),
                        sum(x['gross']>0>=x['net'] for x in part),
                        sum(x['reason']=='stop' for x in part),
                        sum(x['reason']=='target' for x in part),
                        median((x['exit']-x['t'])/60000 for x in part),
                        10000*sum(x['gross'] for x in part)/sum(x['weight'] for x in part)])
    return out

def export(root):
    data=load(root)
    previous=root.parent/'trend/base.json'
    old=json.loads(previous.read_text()) if previous.exists() else {}
    ledgers={}
    table=[]
    def evaluate(key,rs,start,end):
        curve=path(data,rs,start,end)
        result=metrics(rs)
        assert result[3]==risk(curve)[0]
        details=[*result,*risk(curve)[1:],*interval(curve)]
        print(key,[round(v,4) for v in details])
        table.append([key,*details])
        ledgers[key]=rs
    for key,start,end in [('dev',DEV,END),('test',BLIND,DEV),('early',utc('2021-06-01'),BLIND),
                          ('autumn',utc('2026-09-21'),END)]:
        rows=compare(data,start,end)
        if key in old:assert rows==old[key]
        evaluate(key,rows,start,end)
        if key=='test':
            for d in (1,-1):
                part=[[x for x in r if x['side']==d] for r in rows]
                evaluate('component'+str(d),part,start,end)
            part=[[x for x in r if datetime.fromtimestamp(x['exit']/1000,UTC).year!=2024] for r in rows]
            print('excluding 2024',metrics(part))
    with (root/'exit_comparison.csv').open('w',newline='') as f:
        w=csv.writer(f)
        w.writerow(['sample','method','n','gross','after_trading','net','exit_dd','stress','without_best'])
        for tag,start,end in [('test',BLIND,DEV),('old_year',DEV,utc('2026-06-01'))]:
            for method in ('fixed','trail','channel'):
                parts=[run(data,start,end,n,style,method) for n,style,_ in MODELS]
                w.writerow([tag,method,*metrics(parts)])
    with (root/'metrics.csv').open('w',newline='') as f:
        csv.writer(f).writerows([['sample','n','gross','after_trading','net','exit_dd','stress',
                                  'without_best','marked_dd','worst_24h','block_low','block_high'],*table])
    with (root/'prior.csv').open('w',newline='') as f:
        csv.writer(f).writerows([['sample','mode','scope','n','gross','fees_only','slippage_included',
                                  'funding_included','flipped','stop','target','median_minutes','gross_bp'],*prior(root.parent)])
    with (root/'trades.csv').open('w',newline='') as f:
        w=csv.writer(f)
        w.writerow(['sample','model','entry_utc','exit_bar_utc','symbol','direction','entry','initial_stop',
                    'exit_price','reason','sleeve_weight','gross_pct','fee_pct','slippage_pct','funding_pct','net_pct'])
        for key,rows in ledgers.items():
            if key not in ('early','test','dev'):continue
            for model,r in zip(MODELS,rows):
                for x in r:
                    w.writerow([key,model[1],*(datetime.fromtimestamp(x[k]/1000,UTC).isoformat() for k in ('t','exit')),
                                x['symbol'],x['side'],x['entry'],x['stop'],x['price'],x['reason'],x['weight'],
                                100*x['gross'],.05*x['turnover'],.02*x['turnover'],.02*x['fund'],100*net(x)])
    return ledgers

if __name__=='__main__':
    root=Path(sys.argv[1])
    records=export(root)
    (root/sys.argv[2]).write_text(json.dumps(records,allow_nan=False),encoding='utf8')
