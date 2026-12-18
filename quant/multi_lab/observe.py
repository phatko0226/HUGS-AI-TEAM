"""Run parallel local paper ledgers with one-hour delayed entries, public GET only."""
import json,sys,time,traceback
from concurrent.futures import ThreadPoolExecutor
from multi_ai.watch import now,extend,model_at
from multi_ai.backtest import dataset,COINS,START,END,H,candidates,wallet,new_day,write
from refresh_public import get
from .study import OUT
from .policy import open_paper,advance,pick,book_fill

STATE=OUT/'observe.json'
MODES=('base','G','PGH','B','BPGH')

def snapshot(sym):
    inst=sym+'-USDT-SWAP'
    spec=get('public/instruments?instType=SWAP&instId='+inst)[0]
    book=get('market/books?instId='+inst+'&sz=50')[0]
    if spec['instId']!=inst or spec['ctValCcy']!=sym or spec['ctType']!='linear':
        raise ValueError('contract type')
    return spec,book

def probe():
    with ThreadPoolExecutor(3) as pool:books=dict(zip(COINS,pool.map(snapshot,COINS)))
    clock=now()
    report={}
    for sym,(spec,b) in books.items():
        # Test depth at the minimum allowed contract quantity. Not an account order.
        q=float(spec['minSz'])
        report[sym]=dict(ts=b['ts'],size=q,buy=book_fill(b,1,q,clock),sell=book_fill(b,-1,q,clock))
    OUT.mkdir(exist_ok=True,parents=True)
    write(OUT/('probe_'+str(clock)+'.json'),report)
    return report

def settle(ledger,data,start,end,plan):
    flags='' if plan=='base' else plan
    w=ledger['wallet']
    for t in range(start,end,H):
        new_day(w,t)
        i=(t-START)//H
        x=ledger.get('pending')
        if x and x['t']+H==t:
            b=data[x['sym']][i]
            ok=bool(b.v and open_paper(w,dict(x,t=t),b.o,.0007,flags))
            ledger['opens'].append(dict(t=t,ok=ok,sym=x['sym']))
            ledger['pending']=None
        if w['pos']:
            r=advance(w,data[w['pos']['sym']][i],.0007,.0002,False,flags)
            if r:ledger['rows'].append(r)
    new_day(w,end)

def once():
    end=now()//H*H
    if end<END:raise ValueError('before research cut')
    OUT.mkdir(exist_ok=True,parents=True)
    state=json.loads(STATE.read_text()) if STATE.exists() else dict(hour=end,log=[],ledgers={
        mode:dict(wallet=wallet(),rows=[],opens=[],pending=None) for mode in MODES})
    if state['hour']>end:raise ValueError('clock reversed')
    if state.get('seen')==end:return 'already processed'
    data=dataset()
    with ThreadPoolExecutor(3) as pool:
        for s,extra in zip(COINS,pool.map(lambda s:extend(s,end),COINS)):data[s].extend(extra)
    t=end//(4*H)*(4*H)
    regime,events=candidates(data,True)[t]
    model=model_at(data,end)
    stamp=now()
    if stamp//H*H!=end:raise ValueError('crossed hour')
    decisions={}
    for mode,ledger in state['ledgers'].items():
        settle(ledger,data,state['hour'],end,mode)
        w=ledger['wallet']
        action='between_signals'
        if t==end:
            if stamp-end>=H-60000:action='late'
            elif ledger['pending'] or w['locked'] or w['pos']:action='occupied'
            else:
                x=pick(t,events,model,ledger['rows'],'' if mode=='base' else mode)
                ledger['pending']=x
                action='skip' if not x else x
        decisions[mode]=dict(action=action,equity=w['value'])
    row=dict(t=end,observed=stamp,regime=regime,signal_close=t,events=events,decisions=decisions)
    state['log'].append(row)
    state.update(seen=end,hour=end)
    write(STATE,state)
    return row

if __name__=='__main__':
    if '--probe' in sys.argv:print(probe())
    elif '--loop' not in sys.argv:print(once())
    else:
        while not (OUT/'STOP').exists():
            try:
                print(once(),flush=True)
                wait=3650-time.time()%3600
            except Exception:
                traceback.print_exc()
                wait=60
            deadline=time.monotonic()+wait
            while time.monotonic()<deadline and not (OUT/'STOP').exists():time.sleep(5)
