"""Independent, opt-in policies on top of the frozen multi_ai broker."""
from math import isfinite
from multi_ai.history import H
from multi_ai.experts import route
from multi_ai.router import choose
from multi_ai.paper import enter,step

def recency(history,cut,base):
    sums={}
    for r in history:
        if r['exit']>=cut: continue
        w=2**(-(cut-r['exit']-H)/(365*24*H))
        k=r['rule']
        for tag in (k[0],k,k+'/'+r['state']):
            x,n=sums.get(tag,(0.,0.))
            sums[tag]=(x+w*max(-50,min(200,r['net']*10000)),n+w)
    def estimate(k,prior,count):
        x,n=sums.get(k,(0.,0.))
        return (x+prior*count)/(n+count)
    table={}
    for tag,row in base['table'].items():
        rule=tag.split('/')[0]
        prior=estimate(rule[0],0,50)
        table[tag]=dict(row,bp=estimate(tag,estimate(rule,prior,40),60))
    return dict(base,table=table)

def allowed(t,x,rows):
    stops=0
    for r in reversed(rows):
        age=t-(r['exit']+H)
        if age<0: raise ValueError('unclosed trade')
        if age>=24*H:break
        if age<8*H and x['sym']==r['sym']:return False
        if r['d']==x['d'] and r['reason'] in ('stop','gap','day_limit','day_gap') and r['net']<0:
            stops+=1
    return stops<2

def pick(t,events,model,rows,flags):
    if 'G' in flags:
        events=[x for x in events if allowed(t,x,rows)]
    if 'B' in flags:return choose(events,'B',None)[0]
    return route(events,model)[0]

def scale(x):
    # Two return horizons and a path-efficiency score. Never lever up.
    fast=x['fast']/(x['vol']*30**.5)
    slow=x['slow']/(x['vol']*120**.5)
    support=sum(max(-1,min(1,z*x['d'])) for z in (fast,slow,x['trend']*3))/3
    return .75+.25*support

def open_paper(w,x,p,fee,flags):
    if not enter(w,x,p,fee):return False
    if 'P' in flags:
        z=w['pos']
        factor=scale(x)
        if z['units']*p*factor<w['cash']*.005:
            w['pos']=None
            return False
        for k in ('units','left','fees'):z[k]*=factor
    return True

def advance(w,b,fee,carry,force,flags):
    z=w['pos']
    if 'H' in flags and z['partial']:
        # Lock the remaining leg near cost after a partial, effective next bar.
        d=z['d']
        floor=(z['price']*(1+d*fee)+d*z['carry']/z['units'])/(1-d*fee)
        if d*(floor-z['stop'])>0:z['stop']=floor
    return step(w,b,fee,carry,force)

def book_fill(book,d,contracts,now):
    if d not in (1,-1) or not 0<=now-int(book['ts'])<=30000: raise ValueError('stale or invalid quote')
    if not isfinite(contracts) or contracts<=0:raise ValueError('quantity')
    ask,bid=float(book['asks'][0][0]),float(book['bids'][0][0])
    if not 0<bid<ask or not isfinite(ask):raise ValueError('crossed quote')
    left,cost=contracts,0.
    last=ask if d==1 else bid
    for row in book['asks' if d==1 else 'bids']:
        p,q=map(float,row[:2])
        if not (isfinite(p) and isfinite(q) and p>0 and q>0 and d*(p-last)>=0):raise ValueError('bad level')
        take=min(q,left)
        cost+=take*p
        left-=take
        last=p
        if left<=1e-12:
            vwap=cost/contracts
            bp=d*(vwap/((ask+bid)/2)-1)*10000
            return dict(vwap=vwap,impact_bp=bp,within_budget=bp<=2)
    raise ValueError('insufficient visible depth')
