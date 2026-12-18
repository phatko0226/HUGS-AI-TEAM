"""Rescore fixed feature streams with either rolling model vintage."""
import json
from itertools import groupby
from .study import OUT,dataset,rates,wallet,run_day,features,summary,write

def check():
    paths={k:OUT/('fall_'+k) for k in ('run','seq')}
    models={k:json.loads((p/'audit.json').read_text())['models'] for k,p in paths.items()}
    streams={k:groupby(map(json.loads,open(p/'events.jsonl')),key=lambda r:r['ny'][:10]) for k,p in paths.items()}
    funding=rates()
    a={v+'_'+m:wallet() for v in paths for m in paths}
    for day,start,end,data in dataset('fall'):
        for v,stream in streams.items():
            date,group=next(stream)
            assert date==day
            events=list(group)
            for m in models:
                fit=models[m][day]
                assert fit['cut']==start and (fit['last'] or 0)<start
                coef=fit['weights']
                for x in events:x['pred']=None if coef is None else float(features(x)@coef)
                run_day(a[v+'_'+m],events,data,end,funding)
    result=[summary(k,v) for k,v in a.items()]
    print([(r['mode'],r['n'],round(r['net'],4)) for r in result])
    write(OUT/'sensitivity.json',result)
if __name__=='__main__':check()
