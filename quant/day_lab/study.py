from .feed import ALL,COINS,RWA,ROOT,OUT,load,write
from .engine import simulate,signals
from .sessions import H,phase
import csv,json,math

def rates():
    out={}
    for s in ALL:
        for folder in ('pair_sept','pair_oct','pair_early','pair_nov','pair_gap','public_v3'):
            for t,v in json.loads((ROOT.parent/folder/(s+'_rates.json')).read_text()).items():
                if out.setdefault((s,int(t)),v)!=v:raise ValueError('conflicting rates')
    return out

def replay(may=False):
    accounts={}
    funding=None if may else rates()
    for day,start,end,data in load(may):
        book=signals(data,start,end)
        groups={'US_coin':COINS} if may else {'combined':ALL}
        if len(data)>5:groups.update(US_coin=COINS,US_stock=RWA,US_all=ALL)
        elif not may:groups.update(weekend=COINS)
        for group,u in groups.items():
            for rules in ('B','K','O','F','BKOF'):
                for case,fee,delay in [('normal',.0007,1),('high',.001,1),('zero',0,1),('late',.0007,5)]:
                    key='/'.join([group,rules,case])
                    a=accounts.setdefault(key,dict(value=1.,peak=1.,dd=0.,days=[],trades=[]))
                    initial=a['value']
                    cash,rows,marks=simulate(data,book,start,end,u,rules,initial,
                        {} if case=='zero' else funding,fee,delay)
                    for v in marks:
                        a['peak']=max(a['peak'],v)
                        a['dd']=max(a['dd'],1-v/a['peak'])
                    for r in rows:
                        assert start<=r['entry']<=r['exit']<end
                        assert phase(r['entry'],r['sym'] in COINS)=='open'
                        if group=='weekend':assert r['sym'] in COINS
                    a['trades'].extend(rows)
                    a['days'].append((day,cash/initial-1,len(rows)))
                    a['value']=cash
    summary=[]
    for key,a in accounts.items():
        tr=a['trades']
        days=a['days']
        assert math.isclose(a['value'],math.prod(1+r['net'] for r in tr))
        summary.append(dict(mode=key,sessions=len(days),active=sum(n>0 for _,_,n in days),
            trades=len(tr),long=sum(r['d']==1 for r in tr),net=100*(a['value']-1),
            dd=a['dd']*100,worst_day=100*min(r for _,r,_ in days),
            cost_pp=100*sum(r['fees']+r['funding'] for r in tr)))
    tag='may' if may else 'fall'
    write(OUT/(tag+'.json'),accounts)
    with (OUT/(tag+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(summary[0]))
        w.writeheader()
        w.writerows(summary)
    print(tag,len(summary))
if __name__=='__main__':
    replay()
    replay(True)
