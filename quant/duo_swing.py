"""Exploratory transfer to 4H data already used for earlier research."""
from duo_rules import frames,ema,lag,roll,kim,bul,np
from duo_data import OUT,COINS
from trend_review import load,START,END,DEV,STEP,net,stats,report,utc,json,sys
from trend_risk import risk,path

def setups(a):
    f=frames(a,1)
    o,h,l,c,v=f
    atr=roll(h-l,20)
    mid=roll(c,20)
    slow=roll(c,120)
    for k,rule,d,sl,tp in kim(f):
        if k<200:continue
        if rule=='K_triangle':
            if d*(mid[k]-slow[k])<=0:continue
            # Wait for a retest after the break. Cancel on loss of the original pivot.
            edge=max(h[k-5:k]) if d==1 else min(l[k-5:k])
            for j in range(k+1,min(k+5,len(a))):
                z=a[j]
                dip=z.l if d==1 else z.h
                if d*(dip-sl)<=0 or d*(z.c-edge)<0:break
                if (z.h>=tp if d==1 else z.l<=tp):break
                if d*(dip-edge)<=.2*atr[k] and d*(z.c-z.o)>0:
                    yield j,rule,d,sl,tp
                    break
        else:
            if d*(c[k]-slow[k])<0:yield k,rule,d,sl,tp
    for k,rule,d,sl,tp in bul(f):
        if rule=='B_pull':
            # Give the EMA25 retest room down to the last five-bar pivot.
            extreme=min(l[k-4:k+1]) if d==1 else max(h[k-4:k+1])
            sl=extreme-.3*d*atr[k]
        yield k,rule,d,sl,tp

def exit_trade(a,i,end,d,sl,tp,name,method):
    p=a[i].o
    r=d*(p-sl)
    left=1.
    cash=fund=0.
    pending=False
    for j in range(i,min(end,i+30)):
        b=a[j]
        if j>i and b.t%(2*STEP)==0:fund+=left*b.o/p
        if not b.v:continue
        worst,best=(b.l,b.h) if d==1 else (b.h,b.l)
        if d*(b.o-sl)<=0 or pending:
            px=b.o
            why='gap' if d*(b.o-sl)<=0 else 'slow'
            break
        if d*(worst-sl)<=0:
            px=sl
            why='stop'
            break
        if left==1 and d*(best-tp)>=0:
            if method=='full':
                px=tp
                why='target'
                break
            cash=.5*tp
            left=.5
        if name[0]=='B' and j==i+1 and d*(b.c-p)<.25*r and left==1:
            pending=True
        if left<1:
            level=min(z.l for z in a[j-4:j+1]) if d==1 else max(z.h for z in a[j-4:j+1])
            if d*(level-sl)>0:sl=level
    else:
        px=b.c
        why='timeout'
    return b.t,cash+left*px,fund,why,left<1

def test(data,signals,start,end,who,method):
    rows=[]
    busy=-1
    for t,sym,k,name,d,sl,tp in signals:
        if not start<=t<end or not name.startswith(who) or t<=busy:continue
        a=data[sym]
        i=k+1
        if not a[i].v:continue
        p=a[i].o
        risk=d*(p-sl)/p
        if not .005<=risk<=.08 or d*(tp-p)/p<1.5*risk:continue
        w=min(.25,.0025/(risk+.006))
        busy,px,f,why,partial=exit_trade(a,i,(end-START)//STEP,d,sl,tp,name,method)
        rows.append(dict(t=t,exit=busy,symbol=sym,rule=name,side=d,entry=p,price=px,weight=w,
                         stop=float(sl),target=tp,partial=partial,gross=w*d*(px/p-1),
                         turnover=w*(1+px/p),fund=w*f,reason=why))
    return rows

if __name__=='__main__':
    data=load(OUT.parent/'trend_full')
    signals=sorted((a[k].t+STEP,sym,k,*s) for sym,a in data.items() for k,*s in setups(a))
    windows={'dev':(DEV,END),'back':(utc('2021-06-01'),DEV)}
    for tag,(start,end) in windows.items():
        result={}
        for who in ('K','B'):
            for method in ('full','half'):
                r=test(data,signals,start,end,who,method)
                result[who+method]=r
                print(tag,who,method,report(r))
        (OUT/('swing_'+tag+sys.argv[1]+'.json')).write_text(json.dumps(result,allow_nan=False),encoding='utf8')
