from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo,ZoneInfoNotFoundError
from multi_ai.history import ROOT,COINS,H

OUT=ROOT.parent/'day_lab'
M=60000
try:NY=ZoneInfo('America/New_York')
except ZoneInfoNotFoundError:
    with (OUT/'deps/tzdata/zoneinfo/America/New_York').open('rb') as f:NY=ZoneInfo.from_file(f)
CLOSED={2026:'0101 0119 0216 0403 0525 0619 0703 0907 1126 1225',
        2027:'0101 0118 0215 0326 0531 0618 0705 0906 1125 1224',
        2028:'0117 0221 0414 0529 0619 0704 0904 1123 1225'}
EARLY={'2026-11-27','2026-12-24','2027-11-26','2028-07-03','2028-11-24'}

def hours(day,crypto=False):
    if day.year not in CLOSED:raise ValueError('refresh NYSE calendar')
    if crypto and day.weekday()>=5:
        start=datetime.combine(day,time(0),NY)
        return int(start.timestamp()*1000),int((start+timedelta(days=1)).timestamp()*1000)
    if day.weekday()>=5 or day.strftime('%m%d') in CLOSED[day.year].split():return None
    def ms(h,m):
        return int(datetime.combine(day,time(h,m),NY).timestamp()*1000)
    return ms(9,30),ms(13 if str(day) in EARLY else 16,0)

def sessions(first,last,crypto=False):
    d=date.fromisoformat(first)
    while d<=date.fromisoformat(last):
        span=hours(d,crypto)
        if span:yield str(d),*span
        d+=timedelta(days=1)

def phase(t,crypto=False):
    span=hours(datetime.fromtimestamp(t/1000,NY).date(),crypto)
    if not span or not span[0]<=t<span[1]:return 'closed'
    if span[1]-span[0]>10*H:return 'open' if t<span[1]-M else 'flatten'
    if t>=span[1]-5*M:return 'flatten'
    if t>=span[1]-30*M:return 'exit_only'
    return 'open'
