"""Public, signal-only intraday scanner. No orders and no account endpoints."""
from datetime import datetime
from .feed import read_page,parse,ThreadPoolExecutor
from .sessions import M,NY,hours,phase
from .universe import current,get
from .engine import signals

def bars(s,start,end):
    result={}
    cursor=end
    while cursor>start-210*M:
        page=read_page(f'market/history-candles?instId={s}-USDT-SWAP&bar=1m&limit=300&after={cursor}')
        for row in page:
            b=parse(row)
            if b.t<end:result[b.t]=b
        nxt=min(result)
        if nxt>=cursor:raise ValueError('pagination')
        cursor=nxt
    return [result[t] for t in range(start-210*M,end,M)]

def scan():
    names=current()
    stamp=int(get('public/time')[0]['ts'])
    cut=stamp//M*M
    span=hours(datetime.fromtimestamp(cut/1000,NY).date(),True)
    if not names or not span or phase(cut+M,True)!='open' or cut<=span[0]:
        return dict(status='no_entry',t=stamp)
    with ThreadPoolExecutor(3) as pool:
        data=dict(zip(names,pool.map(lambda s:bars(s,span[0],cut),names)))
    book=signals(data,span[0],cut)
    now=int(get('public/time')[0]['ts'])
    if now>=cut+M:return dict(status='expired',t=now)
    return dict(status='research_only',universe=names,decision=cut,earliest=cut+M,
                candidates=book.get(210+(cut-span[0])//M,[]))
if __name__=='__main__':print(scan())
