"""Public-only forward observation. Simulate a committed signal one hour later."""
import json, time, sys, traceback
from concurrent.futures import ThreadPoolExecutor
from refresh_public import get
from setups import parse
from .backtest import (ROOT, COINS, H, START, END, dataset, wallet, new_day,
    enter, step, candidates, month, learn, route, write, FAMILIES, replay)

STATE=ROOT/'forward.json'

def now():
    t=int(get('public/time')[0]['ts'])
    if abs(time.time()*1000-t)>90000:raise ValueError('clock mismatch')
    return t

def extend(s,end):
    extra={}
    cursor=end
    while cursor>END:
        page=get(f'market/history-candles?instId={s}-USDT-SWAP&bar=1H&limit=300&after={cursor}')
        for r in page:
            if END<=int(r[0])<end:extra[int(r[0])]=parse(r)
        nxt=min(int(r[0]) for r in page)
        if nxt>=cursor:raise ValueError('pagination')
        cursor=nxt
    return [extra[t] for t in range(END,end,H)]

def model_at(data,t):
    cut=month(t)
    path=ROOT/f'forward_model_{cut}.json'
    if path.exists():return json.loads(path.read_text())
    if cut==month(END):
        model=json.loads((ROOT/'v2.json').read_text())['experts'][str(cut)]
    else:
        book=candidates(data)
        history=[r for k in FAMILIES for r in replay(data,book,{},START,cut,k)['trades']
                 if r['reason']!='sample_end']
        model=learn(history,cut)
    write(path,model)
    return model

def settle(state,data,end):
    w=state['wallet']
    for t in range(state['hour'],end,H):
        new_day(w,t)
        i=(t-START)//H
        x=state.get('pending')
        if x and x['t']+H==t:
            b=data[x['sym']][i]
            ok=bool(b.v and enter(w,dict(x,t=t),b.o))
            state['log'].append(dict(t=t,action='paper_open' if ok else 'skip_price_or_risk'))
            state['pending']=None
        if w['pos']:
            row=step(w,data[w['pos']['sym']][i])
            if row:state['log'].append(dict(t=t,action='paper_exit',trade=row))
    new_day(w,end)
    state['hour']=end

def once():
    end=now()//H*H
    if end<END:raise ValueError('clock before sample end')
    state=json.loads(STATE.read_text()) if STATE.exists() else dict(hour=end,wallet=wallet(),log=[])
    if state['hour']>end:raise ValueError('clock reversed')
    if state.get('observed')==end:return 'already processed'
    data=dataset()
    with ThreadPoolExecutor(3) as pool:
        for s,extra in zip(COINS,pool.map(lambda s:extend(s,end),COINS)):
            data[s].extend(extra)
    settle(state,data,end)
    t=end//(4*H)*(4*H)
    regime,events=candidates(data,True)[t]
    model=model_at(data,end)
    observed=now()
    if observed//H*H!=end:raise ValueError('refresh crossed hour')
    action='between_signals'
    if t==end:
        w=state['wallet']
        if w['locked'] or w['pos'] or state.get('pending'):action='busy_or_locked'
        elif observed-end>=H-60000:action='late'
        else:
            state['pending'],action=route(events,model)
    row=dict(t=end,observed=observed,signal_bar=t,state=regime,action=action,
             events=events,scheduled=state.get('pending'),cut=model['cut'],equity=state['wallet']['value'])
    state['log'].append(row)
    state['observed']=end
    write(STATE,state)
    return row

def main():
    if '--loop' not in sys.argv:
        print(once())
        return
    while not (ROOT/'STOP').exists():
        try:
            print(once(),flush=True)
            wait=3650-time.time()%3600
        except Exception:
            traceback.print_exc()
            wait=60
        deadline=time.monotonic()+wait
        while time.monotonic()<deadline and not (ROOT/'STOP').exists():time.sleep(5)

if __name__=='__main__':main()
