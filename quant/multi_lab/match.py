"""Match identical signals and separate changes in executed trades from timing."""
import json,math
from .study import OUT,ROOT,VALID,FINAL,END,trial,dataset,candidates,write
from .latency import partial

def key(x):
    return (x['t'],x['sym'],x['d'],x['rule'])

def run():
    data=dataset()
    book=candidates(data)
    models={int(t):m for t,m in json.loads((ROOT/'v2.json').read_text())['experts'].items()}
    original=json.loads((OUT/'compare.json').read_text())['trades']
    output={}
    for period,start,end in [('early',VALID,FINAL),('recent',FINAL,END)]:
        for mode in ('B','G'):
            old=original[period+'/'+mode+'/normal']
            _,new,_=trial(data,book,models,start,end,mode,entry_bar=lambda s,b:partial(s,b,15))
            a={key(x):x for x in old}
            b={key(x):x for x in new}
            common=a.keys() & b.keys()
            groups=dict(same_old=[a[k] for k in sorted(common)],same_new=[b[k] for k in sorted(common)],
                old_only=[x for k,x in a.items() if k not in b],new_only=[x for k,x in b.items() if k not in a])
            stats={name:dict(n=len(g),log_pp=100*sum(math.log1p(x['net']) for x in g)) for name,g in groups.items()}
            print(period,mode,stats)
            output[period+'/'+mode]=dict(stats=stats,trades=groups)
    write(OUT/'matched.json',output)

if __name__=='__main__':run()
