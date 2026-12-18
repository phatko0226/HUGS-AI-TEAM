"""Choice frozen from development data. Equal capital, no rebalancing."""
from trend_review import *
from datetime import datetime,UTC
from hashlib import sha256
MODELS=[(55,'trend','channel'),(20,'pull','channel')]
def blend(a,b,cost=7,carry=2):
    eq=[.5,.5]
    dd=0
    peak=1
    for _,i,x in sorted((x['exit'],i,x) for i,r in enumerate((a,b)) for x in r):
        eq[i]*=1+net(x,cost,carry)
        peak=max(peak,sum(eq))
        dd=max(dd,1-sum(eq)/peak)
    return round((sum(eq)-1)*100,5),round(dd*100,5)
def compare(data,start,end,**kwargs):
    return [run(data,start,end,*spec,**kwargs) for spec in MODELS]
def cut(rows):
    best=max((net(x),i,j) for i,r in enumerate(rows) for j,x in enumerate(r))
    return [[x for j,x in enumerate(r) if (i,j)!=best[1:]] for i,r in enumerate(rows)]
def metrics(rows):
    return [sum(map(len,rows)),blend(*rows,0,0)[0],blend(*rows,7,0)[0],*blend(*rows),
            blend(*rows,10,4)[0],blend(*cut(rows))[0]]
if __name__=='__main__':
    root=Path(sys.argv[1])
    data=load(root)
    r=compare(data,DEV,END)
    print('dev',metrics(r))
    print('strategy hash',sha256(Path('trend_review.py').read_bytes()).hexdigest())
    if '--test' in sys.argv:
        rows=compare(data,BLIND,DEV)
        print('test',metrics(rows))
        for m in rows:print(report(m),Counter(x['reason'] for x in m))
        for y in range(2022,2026):
            a=[[x for x in m if datetime.fromtimestamp(x['exit']/1000,UTC).year==y] for m in rows]
            print(y,metrics(a))
        for side in (1,-1):
            print(side,metrics([[x for x in m if x['side']==side] for m in rows]))
        for s in COINS:print('omit',s,metrics(compare(data,BLIND,DEV,omit=s)))
        print('delay',metrics(compare(data,BLIND,DEV,delay=1)))
        (root/sys.argv[2]).write_text(json.dumps(dict(dev=r,test=rows),allow_nan=False),encoding='utf8')
