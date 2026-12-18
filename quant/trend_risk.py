"""End-of-bar mark, costs, portfolio concentration and overlapping risk."""
from trend_check import *
from statistics import median

def path(data,rs,start,end,size=1):
    out=[]
    for rows in rs:
        eq=1.
        curve=[]
        j=0
        fund=0
        for t in range(start,end,STEP):
            if j==len(rows) or rows[j]['t']>t:
                curve.append(eq)
                continue
            x=rows[j]
            b=data[x['symbol']][(t-START)//STEP]
            assert b.t==t and x['t']<=t<=x['exit']
            if t>x['t'] and t%(2*STEP)==0:fund+=b.o/x['entry']
            if t==x['exit']:
                assert abs(fund*x['weight']-x['fund'])<1e-9
                eq*=1+size*net(x)
                curve.append(eq)
                j+=1
                fund=0
            else:
                px=b.c/x['entry']
                curve.append(eq*(1+size*x['weight']*(x['side']*(px-1)-.0007*(1+px)-.0002*fund)))
        assert j==len(rows)
        out.append(curve)
    return [1.]+[(x+y)*.5 for x,y in zip(*out)]

def risk(curve):
    peak=1
    dd=0
    worst=0
    for i,v in enumerate(curve):
        peak=max(peak,v)
        dd=max(dd,1-v/peak)
        if i>=6:worst=min(worst,v/curve[i-6]-1)
    return [round(x*100,5) for x in (curve[-1]-1,dd,worst)]

if __name__=='__main__':
    root=Path(sys.argv[1])
    data=load(root)
    for key,rs in json.loads((root/'base.json').read_text()).items():
        start,end=(DEV,END) if key=='dev' else (BLIND,DEV)
        for size in (1,.5,.25):
            print(key,size,risk(path(data,rs,start,end,size)))
        for cost,carry in [(7,1),(7,4),(10,6),(12,8)]:print(cost,carry,blend(*rs,cost,carry))
