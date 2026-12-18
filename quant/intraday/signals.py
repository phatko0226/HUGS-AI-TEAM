"""Indicators at the decision timestamp. Only closed candles are inputs."""
from collections import defaultdict
from statistics import median
import math
from setups import Bar,detect
from day_lab.engine import signals as legacy
from .data import H,M,COINS,phase

SOURCE={'B':'Y1pC1ft8uf4:1922','K':'k_eba9NUM4I:454','W':'x3TfwV2HecU:326',
        'A_abc':'g87eKeb3Iis:1652','A_triangle':'A-jtWMNC4mU:3381','O':'opening-range',
        'F':'failed-break','T':'trend','V':'vwap','R':'range','C':'compression'}
def aggregate(a):
    bars=[]
    for i in range(4,len(a),5):
        g=a[i-4:i+1]
        bars.append(Bar(g[0].t,g[0].o,max(x.h for x in g),min(x.l for x in g),g[-1].c,sum(x.v for x in g)))
    return bars

def add_structures(book,s,a):
    bars=aggregate(a)
    for k in range(44,len(bars)):
        b=bars[k]
        i=5*(k+1)
        for sig in detect(bars[max(0,k-79):k+1],'1H'):
            # Pattern-only dispatch. The decision clock is the actual 5m close.
            name='W_flip' if sig.name=='flip' else 'A_'+sig.name
            book[i].append((s,name,sig.side,b.c,sig.stop,sig.target,0))
        prev=bars[k-3:k]
        older=bars[k-6:k-3]
        compressed=max(z.h for z in prev)<max(z.h for z in older) and min(z.l for z in prev)>min(z.l for z in older)
        for d in (-1,1):
            edge=max(z.h for z in prev) if d==1 else min(z.l for z in prev)
            stop=min(z.l for z in prev) if d==1 else max(z.h for z in prev)
            if d*(b.c-edge)>0 and b.v>median(z.v for z in prev):
                book[i].append((s,'C_break' if compressed else 'T_break',d,b.c,stop,b.c+2*(b.c-stop),2))

def produce(data,start,end,hours,history,weekend):
    book=legacy(data,start,end)
    ctx={}
    for s,a in data.items():
        add_structures(book,s,a)
        vol=pv=0.
        ctx[s]={}
        for i in range(211,len(a)+1):
            b=a[i-1]
            vol+=b.v
            pv+=b.v*(b.h+b.l+b.c)/3
            if i<225 or not vol:continue
            w=a[i-15:i]
            p=b.c
            vwap=pv/vol
            v=sum(u.v for u in w[-5:])
            past=history.get((s,weekend,i),[])
            ref=median(past[-10:]) if len(past)>=3 else sum(u.v for u in a[i-20:i-5])/3
            rv=v/max(ref,1e-9)
            noise=sum(abs(z.c-y.c) for y,z in zip(a[i-16:i-1],w))
            eff=(p-a[i-16].c)/max(noise,1e-9)
            sigma=math.sqrt(sum(math.log(z.c/y.c)**2 for y,z in zip(a[i-16:i-1],w)))
            t=b.t+M
            h=t//H*H-H
            returns=[hours[s][h]/hours[s][h-n*H]-1 for n in (1,4,24)]
            trend=(p/a[i-6].c-1)
            regime='shock' if sigma>.06 else 'trend' if abs(eff)>.32 else 'range'
            ctx[s][i]=dict(vwap=vwap,rv=min(10,rv),eff=eff,sigma=sigma,m5=trend,
                 m15=p/a[i-16].c-1,h1=returns[0],h4=returns[1],day=returns[2],
                 regime=regime,rel_history=len(past),liq=all(u.v for u in w))
            if i%5 or i<240:continue
            for d in (1,-1):
                low=min(z.l for z in w[-5:]) if d==1 else max(z.h for z in w[-5:])
                if d*(p-b.o)<=0:continue
                if d*(p-vwap)>0 and d*(low-vwap)<=0 and d*eff>.15:
                    book[i].append((s,'V_retest',d,p,low,p+2*(p-low),2))
                if regime=='range' and d*(vwap-p)>0 and d*(b.c-a[i-2].c)>0:
                    book[i].append((s,'R_fade',d,p,low,vwap,0))
    result=[]
    for i,items in sorted(book.items()):
        if i<225:continue
        market=median(c[i]['m15'] for c in ctx.values() if i in c) if any(i in c for c in ctx.values()) else 0.
        for s,name,d,p,sl,tp,_ in items:
            if i not in ctx[s]:continue
            t=start+(i-210)*M
            c=ctx[s][i]
            b=data[s][i-1]
            risk=d*(p-sl)/p
            gain=d*(tp-p)/p
            reason=''
            if phase(t,s in COINS)!='open':reason='session'
            elif not c['liq']:reason='no_volume'
            elif c['regime']=='shock':reason='shock'
            elif not .004<=risk<=.03 or gain<max(.009,1.5*risk):reason='distance'
            elif d*(b.c-b.o)<=0:reason='minute'
            elif c['rv']<.8 or c['sigma']<.002:reason='quiet'
            elif name[0] in 'TVWOC' and (d*(p-c['vwap'])<0 or d*c['m5']<=0):reason='trend'
            elif name[0] in 'RFK' and c['regime']=='trend' and d*c['eff']<0:reason='countertrend'
            score=min(3,c['rv'])+min(3,c['sigma']*200)+d*(c['m15']-market)*20
            result.append(dict(t=t,i=i,s=s,name=name,source=SOURCE.get(name,SOURCE.get(name[0])),
                d=d,p=p,sl=sl,tp=tp,risk=risk,gain=gain,market=market,score=score,
                weekend=weekend,block=reason,**c))
    for s,a in data.items():
        for i in range(225,len(a)+1):
            history.setdefault((s,weekend,i),[]).append(sum(u.v for u in a[i-5:i]))
    return result
