"""Freeze a forward-only stock volume ranking at the first regular-session check."""
import csv,json,math,subprocess
from datetime import datetime
from refresh_public import get
from .feed import RWA,COINS,OUT,write
from .sessions import phase,NY

def listed():
    syms=set()
    for name,field in [('nasdaqlisted','Symbol'),('otherlisted','ACT Symbol')]:
        url='https://www.nasdaqtrader.com/dynamic/SymDir/'+name+'.txt'
        raw=subprocess.check_output(['curl','-q','-fsS','--max-time','20',url])
        rows=raw.decode('utf-8-sig',errors='replace').splitlines()
        if len(rows)<1000 or 'File Creation Time' not in rows[-1]:raise ValueError('listing feed')
        stamp=datetime.strptime(rows[-1].split('|')[0].split(': ')[1],'%m%d%Y%H:%M').replace(tzinfo=NY)
        if abs((datetime.now(NY)-stamp).total_seconds())>5*86400:raise ValueError('stale listing')
        syms.update(x[field] for x in csv.DictReader(rows,delimiter='|') if x['Test Issue']=='N')
    return syms

def rank(stocks,instruments,tickers,now):
    eligible={x['instId'] for x in instruments if x['instCategory']=='3' and x['state']=='live'
        and x['instId'].endswith('-USDT-SWAP') and x['instId'].split('-')[0] in stocks}
    volumes={}
    for x in tickers:
        if x['instId'] not in eligible:continue
        s=x['instId'].split('-')[0]
        if s in RWA or not 0<=now-int(x['ts'])<=120000:continue
        v=float(x['volCcy24h'])
        if math.isfinite(v) and v>0:volumes[s]=v
    return sorted(volumes.items(),key=lambda z:(-z[1],z[0]))[:10]

def snapshot():
    stocks=listed()
    instruments=get('public/instruments?instType=SWAP')
    tickers=get('market/tickers?instType=SWAP')
    t=int(get('public/time')[0]['ts'])
    top=rank(stocks,instruments,tickers,t)
    if len(top)!=10:raise ValueError('incomplete ranking')
    return dict(t=t,extra=top)

def permitted(t,snap=None):
    permitted_symbols=list(COINS) if phase(t,True)=='open' else []
    if phase(t)=='open':
        permitted_symbols.extend(RWA)
        if snap and snap['t']<=t and phase(snap['t'])=='open' and datetime.fromtimestamp(
                snap['t']/1000,NY).date()==datetime.fromtimestamp(t/1000,NY).date():
            permitted_symbols.extend(x[0] for x in snap['extra'])
    return permitted_symbols

def current():
    OUT.mkdir(exist_ok=True,parents=True)
    t=int(get('public/time')[0]['ts'])
    date=datetime.fromtimestamp(t/1000,NY).date()
    path=OUT/('stocks_'+str(date)+'.json')
    if phase(t)=='open':
        if not path.exists():
            snap=snapshot()
            if phase(snap['t'])!='open':return []
            write(path,snap)
            t=snap['t']
        return permitted(t,json.loads(path.read_text()))
    return permitted(t)

if __name__=='__main__':
    a=snapshot()
    write(OUT/('preview_'+str(a['t'])+'.json'),a)
    print(a,current())
