"""Public-only forward virtual ledger. One writer. No brokerage order methods."""
import time,sys,json,traceback
import numpy as np
from datetime import datetime
from refresh_public import get
from day_lab.sessions import hours
from day_lab.universe import listed,rank,permitted
from multi_lab.policy import book_fill
from .data import OUT,NY,M,H,COINS,ThreadPoolExecutor,write,prices,parse,stamps,phase
from .signals import produce
from .study import features
from .broker import execute
LIVE=OUT/'forward'
STATE=LIVE/'state.json'

def clock():
    t=int(get('public/time')[0]['ts'])
    if abs(time.time()*1000-t)>90000:raise ValueError('clock')
    return t

def universe(t):
    if phase(t)!='open':return permitted(t)
    date=datetime.fromtimestamp(t/1000,NY).date()
    path=LIVE/f'rank_{date}.json'
    if not path.exists():
        stocks=listed()
        instruments=get('public/instruments?instType=SWAP')
        tickers=get('market/tickers?instType=SWAP')
        n=clock()
        rows=rank(stocks,instruments,tickers,n)
        if len(rows)!=10 or phase(n)!='open':raise ValueError('no complete rank')
        raw=[x for x in tickers if x['instId'].split('-')[0] in stocks]
        write(path,dict(t=n,extra=rows,raw=raw))
    return permitted(t,json.loads(path.read_text()))

def micro(s):
    inst=s+'-USDT-SWAP'
    funding=get('public/funding-rate?instId='+inst)[0]
    trades=get('market/trades?instId='+inst+'&limit=100')
    book=get('market/books?instId='+inst+'&sz=50')[0]
    now=clock()
    if not trades or not 0<=now-max(int(r['ts']) for r in trades)<=60000:raise ValueError('stale flow')
    ask=float(book['asks'][0][0])
    bid=float(book['bids'][0][0])
    total=sum(float(r['sz']) for r in trades)
    flow=sum(float(r['sz'])*(1 if r['side']=='buy' else -1) for r in trades)/total
    return dict(t=now,s=s,flow=flow,rate=funding['fundingRate'],spread=(ask-bid)*20000/(ask+bid),
        latency=now-int(book['ts']),depth=book,flow_samples=len(trades),
        buy=book_fill(book,1,1.,now),sell=book_fill(book,-1,1.,now))

def quotes(names):
    def read(s):
        try:return micro(s)
        except Exception as exc:return dict(s=s,error=str(exc))
    with ThreadPoolExecutor(4) as pool:return dict(zip(names,pool.map(read,names)))

def settle(state,cut):
    pending=state.get('pending')
    if not pending or cut<=pending['x']['t']+M:return
    x=pending['x']
    start,end=pending['span']
    bars=list(map(parse,prices(x['s'],start-210*M,min(end,cut),'1m')))
    trade=execute(x,bars,end,None,room=pending['room'],watch=True)
    if isinstance(trade,dict) and trade.get('open'):
        state['mark']=trade
        return
    if isinstance(trade,dict):
        trade.pop('curve')
        state['cash']*=1+trade['net']
        state['count']+=1
        state['stops']+=int(trade['net']<0 and trade['reason'] in ('stop','gap','budget','margin_gap'))
        state['locks'][x['s']]=trade['exit']+31*M
    state['last']=dict(id=x['id'],result=trade)
    state.update(mark=None,pending=None)

def observe():
    LIVE.mkdir(exist_ok=True,parents=True)
    now=clock()
    cut=now//M*M
    state=json.loads(STATE.read_text()) if STATE.exists() else dict(cash=1.,seen=0)
    if state['seen']>=cut:return 'already observed'
    settle(state,cut)
    date=datetime.fromtimestamp(cut/1000,NY).date()
    span=hours(date,True)
    if state.get('date')!=str(date):
        if state.get('pending'):raise ValueError('unresolved session')
        state.update(date=str(date),opening=state['cash'],locks={},count=0,stops=0)
    names=universe(cut)
    row=dict(**stamps(cut),universe=names,decision='no_entry',cash=state['cash'])
    if state.get('pending'):row['decision']='holding'
    elif names and span and cut>=span[0]+15*M and phase(cut+M,True)=='open':
        start,end=span
        def series(s):
            bars=list(map(parse,prices(s,start-210*M,cut,'1m')))
            h=cut//H*H
            hourly={b.t:b.c for b in map(parse,prices(s,h-25*H,h,'1H'))}
            return bars,hourly
        with ThreadPoolExecutor(3) as pool:values=dict(zip(names,pool.map(series,names)))
        data={s:v[0] for s,v in values.items()}
        h={s:v[1] for s,v in values.items()}
        hist={(s,w,i):vs for s,w,i,vs in json.loads((OUT/'fall_seq/history.json').read_text())}
        events=produce(data,start,cut,h,hist,end-start>10*H)
        latest=[x for x in events if x['t']==cut]
        fit=json.loads((OUT/'fall_seq/next.json').read_text())

        if not fit['last']<fit['cut']<=cut:raise ValueError('model date')
        market=quotes(sorted({x['s'] for x in latest if not x['block']}))
        choices=[]
        for i,x in enumerate(latest):
            x.update(id=str(cut)+'_'+str(i),pred=float(features(x)@fit['weights']))
            q=market.get(x['s'],{})
            if x['block']:continue
            if state['count']>=4 or state['stops']>=3 or state['cash']<=.992*state['opening']:x['block']='limit'
            elif state['locks'].get(x['s'],0)>cut:x['block']='cooldown'
            elif x['pred']<=.5:x['block']='low_edge'
            elif 'error' in q or q['latency']>30000 or not q['buy' if x['d']==1 else 'sell']['within_budget']:x['block']='depth'
            elif x['d']*q['flow']<-.6:x['block']='flow'
            else:choices.append(x)
        valid=[x for x in choices if not any(y['s']==x['s'] and y['d']!=x['d'] for y in choices)]
        if valid and clock()<cut+M:
            x=max(valid,key=lambda z:(z['pred'],z['id']))
            state['pending']=dict(x=x,span=span,room=1-.991*state['opening']/state['cash'])
            row['decision']=x['id']
        for x in choices:
            if x['id']!=row['decision']:x['block']='conflict' if x not in valid else 'expired_or_outranked'
        row.update(events=latest,market=market,model=fit['cut'])
    state['seen']=cut
    write(LIVE/(str(cut)+'.json'),dict(row=row,state=state))
    write(STATE,state)
    return row['decision']

if __name__=='__main__':
    LIVE.mkdir(exist_ok=True,parents=True)
    if '--probe' in sys.argv:
        result=quotes(COINS)
        write(LIVE/('probe_'+str(clock())+'.json'),result)
        print({s:r.get('error',r.get('spread')) for s,r in result.items()})
    elif '--loop' in sys.argv:
        while not (LIVE/'STOP').exists():
            try:print(observe(),flush=True)
            except Exception:traceback.print_exc()
            time.sleep( max(1,60-time.time()%60+3) )
    else:print(observe())
