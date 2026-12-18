"""Lock the failed-break reversal and EMA pullback variants before older data checks."""
from duo_swing import *
from duo_holdout import FIRST,BEGIN,LAST,csv,parse
from datetime import datetime,UTC

def failure(a):
    # A failed attempt at a prior extreme, then a confirmed break of SMA20.
    # Take the other side only after the close and never increase loss size.
    o,h,l,c,v=frames(a,1)
    mid=roll(c,20)
    slow=roll(c,120)
    width=roll(h-l,20)
    active=roll(v,20,np.min)>0
    for d in [1,-1]:
        lo=l if d>0 else -h
        p=d*c
        level=lag(roll(lo,20,np.min),4)
        recent=roll(lo,4,np.min)
        flag=(recent<level)&(p>level)&(p>d*mid)&(lag(p)<=d*lag(mid))&(p>d*o)&(p<d*slow)&active
        for i in np.where(flag)[0]:
            yield int(i),'K_failure',d,float(d*(recent[i]-.1*width[i])),float(slow[i])

def evaluate_set(data,first,start,end):
    # Retest the original pair and the standalone variants with identical accounting.
    events=[]
    for sym,a in data.items():
        for engine in (setups,failure):
            for i,name,d,sl,tp in engine(a):
                t=a[i].t+STEP
                if start<=t<end:events.append((t,sym,i,name,d,sl,tp))
    result={}
    for key,method in [('K','full'),('K_failure','full'),('B','half'),('B_pull','half')]:
        rows=[]
        busy=-1
        for t,sym,k,name,d,sl,tp in sorted(events):
            if t<=busy or not name.startswith(key) or (key=='K' and name=='K_failure'):continue
            a=data[sym]
            i=k+1
            if not a[i].v:continue
            p=a[i].o
            width=d*(p-sl)/p
            if not .005<=width<=.08 or d*(tp-p)/p<1.5*width:continue
            w=min(.25,.0025/(width+.006))
            busy,px,f,why,part=exit_trade(a,i,(end-first)//STEP,d,sl,tp,name,method)
            rows.append(dict(t=t,exit=busy,symbol=sym,rule=name,side=d,entry=p,price=px,weight=w,
                             stop=float(sl),target=tp,partial=part,gross=w*d*(px/p-1),
                             turnover=w*(1+px/p),fund=w*f,reason=why))
        result[key]=rows
    return result

if __name__=='__main__':
    data=load(OUT.parent/'trend_full')
    for tag,start,end in [('dev',DEV,END),('back',utc('2021-06-01'),DEV),('fresh',BEGIN,LAST)]:
        first=START
        if tag=='fresh':
            first=FIRST
            data={}
            for s in COINS:
                if s in ('SOL','DOGE'):continue
                with (OUT/('early_'+s+'.csv')).open() as f:a=[parse(r) for r in csv.reader(f)]
                assert [x.t for x in a]==list(range(FIRST,LAST,STEP))
                data[s]=a
        result=evaluate_set(data,first,start,end)
        if tag!='fresh':
            check=json.loads((OUT/('swing_'+tag+'_v1.json')).read_text())
            assert result['K']==check['Kfull'] and result['B']==check['Bhalf']
        for key,rows in result.items():print(tag,key,[float(x) for x in report(rows)])
        (OUT/('locked_'+tag+sys.argv[1]+'.json')).write_text(json.dumps(result,allow_nan=False),encoding='utf8')
