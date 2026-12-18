import json,csv
from datetime import datetime,UTC,timedelta,timezone
from day_lab.feed import load,ALL,RWA,COINS,write,read_page,ThreadPoolExecutor,parse
from day_lab.sessions import ROOT,H,M,sessions,phase,NY
from day_lab.study import rates
from multi_ai.history import utc
OUT=ROOT.parent/'intraday'
CACHE=OUT/'market'
KST=timezone(timedelta(hours=9))
def prices(s,start,end,unit):
    out={}
    cursor=end
    while cursor>start:
        page=read_page(f'market/history-candles?instId={s}-USDT-SWAP&bar={unit}&limit=300&after={cursor}')
        for r in page:
            t=int(r[0])
            if start<=t<end:out[parse(r).t]=r
        nxt=min(int(r[0]) for r in page)
        if nxt>=cursor:raise ValueError(s)
        cursor=nxt
    return [out[t] for t in range(start,end,M if unit=='1m' else H)]

def aug():
    return sessions('2026-08-01','2026-08-31',True)

def get_one(job):
    path,*args=job
    if path.exists():return
    try:write(path,prices(*args))
    except Exception as ex:print('missing',path.name,str(ex)[:100],flush=True)

def bridge():
    return sessions('2026-09-01','2026-09-20',True)

def fetch():
    CACHE.mkdir(exist_ok=True,parents=True)
    jobs=[(CACHE/(s+'_1H.json'),s,utc('2026-08-27')+11*H if s=='TSLL' else utc('2026-07-29'),utc('2026-12-18'),'1H') for s in ALL]
    for day,a,b in [*aug(),*bridge()]:
        for s in (COINS if b-a>10*H else ALL):
            if s=='TSLL' and day<'2026-08-28':continue
            jobs.append((CACHE/(day+'_'+s+'.json'),s,a-210*M,b,'1m'))
    with ThreadPoolExecutor(3) as pool:
        for i,_ in enumerate(pool.map(get_one,jobs)):
            if i%50==0:print(i,len(jobs),flush=True)
    assert all(job[0].exists() for job in jobs)

def hourly():
    return {s:{b.t:b.c for b in map(parse,json.loads((CACHE/(s+'_1H.json')).read_text()))} for s in ALL}

def dataset(tag):
    if tag=='fall':yield from load(False);return
    if tag not in ('aug','bridge'):raise ValueError(tag)
    for day,start,end in (aug() if tag=='aug' else bridge()):
        names=COINS if end-start>10*H else ALL
        yield day,start,end,{s:list(map(parse,json.loads((CACHE/(day+'_'+s+'.json')).read_text()))) for s in names if s!='TSLL' or day>='2026-08-28'}

def stamps(t):
    d=datetime.fromtimestamp(t/1000,UTC)
    return dict(utc=d.isoformat(),ny=d.astimezone(NY).isoformat(),kst=d.astimezone(KST).isoformat())

if __name__=='__main__':fetch()
