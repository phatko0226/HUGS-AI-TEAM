"""Replay on minute bars. Each model runs on a separate hypothetical account."""
from duo_data import OUT,COINS,TEST,window,utc,MIN,Path
from duo_rules import kim,bul,frames
from screen_replay import DEV,read
from portfolio import day
from pair_validation import simulate
from pair_report import summary
import sys,json
H=60*MIN
RWA=('SNDK','SOXL')
EQUITY=[(utc(f'2026-{m}-01'),utc(f'2026-{m}-15')) for m in ('06','08')]
RULES=('K_recover','K_triangle','B_cross','B_pull')
SCALES=(1,5,15)

def settle(a,i,limit,d,stop,target,name,n,tactical):
    price=a[i].o
    risk=d*(price-stop)
    left=1.
    proceeds=carry=0.
    partial=0
    why='timeout'
    pending=False
    for j in range(i,limit):
        b=a[j]
        if j>i and b.t%(8*H)==0:carry+=left*.0002*b.o/price
        if not b.v:continue
        worst,best=(b.l,b.h) if d==1 else (b.h,b.l)
        if d*(b.o-stop)<=0:
            px=b.o
            why='gap'
            break
        if pending:
            px=b.o
            why='slow'
            break
        if d*(worst-stop)<=0:
            px=stop
            why='stop'
            break
        if tactical and name=='B_cross' and not partial:
            first=price+.5*(target-price)
            if d*(best-first)>=0:
                proceeds=.6*first
                left=.4
                partial=1
        if d*(best-target)>=0:
            px=target
            why='target'
            break
        elapsed=j-i+1
        if tactical and name.startswith('B') and elapsed==2*n and d*(b.c-price)<.25*risk:
            pending=True
    else:
        b=a[limit-1]
        px=b.c
        if not b.v:why='stale_mark'
    return b.t,(proceeds+left*px)/price,carry,why,partial

def replay(a,sym,start,end,n):
    assert a[0].t%(n*MIN)==0 and a[0].t<=start and a[-1].t+MIN>=end
    f=frames(a,n)
    for engine in (kim,bul):
        for k,name,d,stop,target in engine(f):
            i=(k+1)*n
            if i>=len(a):continue
            t=a[i].t
            if not start<=t<end or not a[i].v:continue
            p=a[i].o
            if abs(p/a[i-1].c-1)>.003:continue
            risk=d*(p-stop)/p
            gain=d*(target-p)/p
            if not 0<risk<=.025 or gain<max(.0042,1.5*risk):continue
            horizon=20*n if name.startswith('K') else 12*n
            cutoff=min(end,(day(t)+1)*24*H-9*H,t+horizon*MIN)
            j=i+(cutoff-t)//MIN
            for tactical in ([True,False] if name.startswith('B') else [True]):
                ex,ratio,carry,why,partial=settle(a,i,j,d,stop,target,name,n,tactical)
                yield dict(t=t,exit=ex,symbol=sym,rule=name,side=d,entry=p,stop=stop,target=target,
                           risk=risk,ratio=ratio,carry=carry,reason=why,partial=partial,n=n,tactical=tactical)

def collect(mode):
    result=[]
    for (start,end),sub in (DEV if mode=='dev' else [(p,None) for p in (TEST if mode=='test' else EQUITY)]):
        if sub:start,end=utc(start),utc(end)
        for sym in (RWA if mode=='equity' else COINS):
            root=OUT/'equity' if mode=='equity' else OUT
            a=read(OUT.parent/sub,sym,'1m') if sub else window(root,sym,'1m',start-1440*MIN,end,False)
            for n in SCALES:result.extend(replay(a,sym,start,end,n))
    return sorted(result,key=lambda x:(x['t'],x['symbol'],x['rule']))

def evaluate(events):
    out={}
    for n in SCALES:
        for g in (*RULES,'K','B','B_passive'):
            rows=[r for r in events if r['n']==n and r['rule'].startswith(g.split('_passive')[0])
                  and r['tactical']==(g!='B_passive')]
            out[g+str(n)]=simulate(rows)['trades']
    return out

if __name__=='__main__':
    mode=sys.argv[1]
    assert mode in ('dev','test','equity')
    out=evaluate(collect(mode))
    for g,rows in out.items():print(g,*[round(x,4) for x in summary(rows)])
    (OUT/sys.argv[2]).write_text(json.dumps(out,allow_nan=False),encoding='utf8')
