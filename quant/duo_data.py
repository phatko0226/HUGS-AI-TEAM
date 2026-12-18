"""Separate intraday samples for two independent rule sets."""
from screen_extra import window,COINS,ThreadPoolExecutor,Path,utc,MIN
OUT=Path('../../verify/duo_v1')
TEST=[(utc(f'{y}-02-01'),utc(f'{y}-02-15')) for y in range(2022,2026)]
def download(job):
    s,start,end=job
    a=window(OUT,s,'1m',start-1440*MIN,end,True)
    print(s,start,len(a),flush=True)
if __name__=='__main__':
    OUT.mkdir(exist_ok=True)
    with ThreadPoolExecutor(3) as pool:list(pool.map(download,[(s,a,b) for a,b in TEST for s in COINS]))
