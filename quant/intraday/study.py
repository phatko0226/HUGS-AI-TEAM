import csv,math,json,sys,hashlib
from collections import defaultdict,Counter
from itertools import groupby
import numpy as np
from .data import OUT,M,H,COINS,rates,hourly,dataset,write,stamps
from .signals import produce
from .broker import execute

def features(x):
    d=x['d']
    return np.array([1,d,float(x['s'] in COINS),float(x['weekend']),min(3,x['rv'])-1,
        min(3,x['sigma']*100),d*x['eff'],x['risk']*50,min(4,x['gain']/x['risk']),
        *[max(-2,min(2,d*x[k]*f)) for k,f in zip(('m5','m15','h1','h4','day','market'),(100,60,30,20,10,50))],
        *[int(x['name'][0]==f) for f in 'BKWATCVROF']],float)

class Learner:
    def __init__(self):
        self.rows=[]
    def fit(self,start):
        known=[(v,r) for t,v,r in self.rows if t+M<=start]
        if len(known)<60:return None
        a=np.array([v for v,r in known])
        y=np.array([r for v,r in known])
        return np.linalg.solve(a.T@a+80*np.eye(a.shape[1]),a.T@y)
    def update(self,x,r):
        self.rows.append((r['exit'],features(x),max(-40,min(100,r['net']*10000))))

def wallet():
    return dict(cash=1.,peak=1.,dd=0.,worst=0.,days=[],trades=[],why=Counter())

def run_day(ac,events,data,end,funding,kind='ml',mode='trail',fee=.0007,delay=1,leverage=3,scope='all'):
    initial=ac['cash']
    until=0
    cooldown={}
    stopped=total=0
    log={}
    outcomes=[]
    for t,group in groupby(events,key=lambda x:x['t']):
        ready=[]
        for x in group:
            s=x['s']
            why=x['block']
            if not why:
                if scope=='stocks' and s in COINS or scope=='coins' and s not in COINS:why='scope'
                elif t<=until:why='holding'
                elif total>=4 or stopped>=3 or ac['cash']<=initial*.992:why='limit'
                elif t<cooldown.get(s,0):why='cooldown'
                elif kind=='ml' and x['pred'] is None:why='warmup'
                elif kind=='ml' and x['pred']<=.5:why='low_edge'
                else:ready.append(x)
            log[x['id']]=why or 'outranked'
        valid=[]
        for x in ready:
            if any(y['s']==x['s'] and y['d']!=x['d'] for y in ready):log[x['id']]='conflict'
            else:valid.append(x)
        if not valid:continue
        x=max(valid,key=lambda z:((z['pred'] if kind=='ml' else z['score']),z['id']))
        s=x['s']
        room=(ac['cash']-.991*initial)/ac['cash']
        r=execute(x,data[s],end,funding,mode,fee,delay,leverage,room)
        if isinstance(r,str):
            log[x['id']]=r
            until=t+delay*M-M
            continue
        log[x['id']]='filled'
        total+=1
        until=r['exit']
        cooldown[s]=until+31*M
        stopped+=int(r['net']<0 and r['reason'] in ('stop','gap','budget','margin_gap'))
        for u in r.pop('curve'):
            value=ac['cash']*(1+u)
            ac['peak']=max(ac['peak'],value)
            ac['dd']=max(ac['dd'],1-value/ac['peak'])
            ac['worst']=min(ac['worst'],value/initial-1)
        r['base']=ac['cash']
        ac['cash']*=1+r['net']
        ac['trades'].append(r)
        outcomes.append((x,r))
    ac['days'].append([stamps(end-M)['ny'][:10],ac['cash']/initial-1,total])
    ac['why'].update(log.values())
    return log,outcomes

def plans():
    for k in ('rules','ml'):
        for name,opts in [('main',{}),('fixed',dict(mode='fixed')),('timed',dict(mode='timed')),
           ('high',dict(fee=.001)),('zero',dict(fee=0)),('late',dict(delay=5)),
           ('fee',dict(fee=.0005)),('x4',dict(leverage=4)),('x5',dict(leverage=5)),
           ('coins',dict(scope='coins')),('stocks',dict(scope='stocks')),('weekend',{}),('weekday',{})]:
            yield k+'_'+name,dict(kind=k,**opts)

def summary(key,a):
    rows=a['trades']
    assert math.isclose(a['cash'],math.prod(1+r['net'] for r in rows))
    assert all(b['entry']>r['exit'] for r,b in zip(rows,rows[1:]))
    loss=-sum(min(r['net'],0) for r in rows)
    costs=sum(r['base']*r['execution_cost'] for r in rows)
    return dict(mode=key,days=len(a['days']),active=sum(n>0 for _,_,n in a['days']),n=len(rows),
        wins=sum(r['net']>0 for r in rows),long=sum(r['d']==1 for r in rows),net=100*(a['cash']-1),
        dd=100*a['dd'],worst=100*a['worst'],cost_pp=100*costs,
        funding_pp=100*sum(r['base']*r['funding'] for r in rows),
        pf=sum(max(r['net'],0) for r in rows)/loss if loss else None,
        without_best=100*(math.prod(1+v for v in sorted(r['net'] for r in rows)[:-1])-1))

def study(tag,label,model=None,history=None):
    if history is None:history={}
    hours=hourly()
    funding=rates() if tag=='fall' else None
    if model is None:model=Learner()
    ac={key:wallet() for key,_ in plans()}
    matched=[]
    first=None
    models={}
    path=OUT/(tag+'_'+label)
    path.mkdir(exist_ok=True)
    with (path/'events.jsonl').open('w',encoding='utf8') as stream:
        for day,start,end,data in dataset(tag):
            weekend=end-start>10*H
            events=produce(data,start,end,hours,history,weekend)
            coef=model.fit(start)
            if coef is not None and not first:first=day
            models[day]=dict(cut=start,last=max((r[0] for r in model.rows),default=None),
                             count=len(model.rows),weights=None if coef is None else coef.tolist())
            for j,x in enumerate(events):
                x.update(id=day+'_'+str(j),pred=None if coef is None else float(features(x)@coef))
            for key,opts in plans():
                if (key.endswith('_weekend') and not weekend) or (key.endswith(('_weekday','_coins','_stocks')) and weekend):continue
                log,filled=run_day(ac[key],events,data,end,funding,**opts)
                if key.endswith('_main'):
                    for x in events:x[key]=log[x['id']]
                    for x,r in filled:
                        other=execute(x,data[x['s']],end,funding,'fixed')
                        assert other['entry']==r['entry'] and other['price']==r['price']
                        matched.append(dict(policy=key,id=x['id'],trail=r['net'],fixed=other['net']))
            # One training label per symbol, direction, family and half hour.
            seen=set()
            for x in events:
                print(json.dumps(dict(**x,**stamps(x['t'])),allow_nan=False),file=stream)
                bucket=(x['s'],x['name'][0],x['d'],(x['i']-210)//30)
                if x['block'] or bucket in seen:continue
                r=execute(x,data[x['s']],end,funding)
                if isinstance(r,dict):
                    model.update(x,r)
                    seen.add(bucket)
    for kind in ('rules','ml'):
        for lev in [4,5]:
            assert ac[kind+'_main']['cash']==ac[kind+'_x'+str(lev)]['cash']
    new=model.fit(end)
    write(path/'next.json',dict(cut=end,last=max(r[0] for r in model.rows),weights=None if new is None else new.tolist()))
    write(path/'history.json',[[s,w,i,vs[-10:]] for (s,w,i),vs in history.items()])
    result=[summary(k,a) for k,a in ac.items()]
    with (path/'summary.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(result[0]))
        w.writeheader()
        w.writerows(result)
    write(path/'audit.json',dict(accounts=ac,matched=matched,models=models,first=first))
    print(tag,first,len(model.rows),[(r['mode'],r['n'],round(r['net'],3)) for r in result if r['mode'].endswith('main')],flush=True)
def sequential(label):
    model=Learner()
    history={}
    for tag in ('aug','bridge','fall'):
        study(tag,label,model,history)

if __name__=='__main__':
    if sys.argv[1]=='sequence':sequential(sys.argv[2])
    else:study(*sys.argv[1:])
