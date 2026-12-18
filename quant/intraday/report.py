from .data import OUT,stamps,phase,COINS,write,M
import hashlib,csv,json,math
import numpy as np
from collections import Counter

def save(name,rows):
    with (OUT/name).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

def audit(tag,label):
    path=OUT/(tag+'_'+label)
    obj=json.loads((path/'audit.json').read_text())
    seen=set()
    fired=set()
    with (path/'events.jsonl').open() as stream:
        for line in stream:
            x=json.loads(line)
            assert x['id'] not in seen and x['source'] and x['ml_main'] and x['rules_main']
            seen.add(x['id'])
            if x['ml_main']=='filled':fired.add(x['id'])
    for m in obj['models'].values():
        if m['last']:assert m['last']+M<=m['cut']
    for k,a in obj['accounts'].items():
        for r in a['trades']:
            assert r['id'] in seen
            assert phase(r['entry'],r['s'] in COINS)=='open'
            assert phase(r['exit'],r['s'] in COINS)!='closed'
            assert stamps(r['exit'])['ny'][:10]==stamps(r['entry'])['ny'][:10]
            assert abs(r['net']-r['gross']+r['execution_cost']+r['funding'])<1e-9
    assert fired=={r['id'] for r in obj['accounts']['ml_main']['trades']}
    return obj,len(seen)

def main():
    for tag in ['aug','fall']:
        for filename in ('events.jsonl','audit.json','summary.csv'):
            assert (OUT/(tag+'_run')/filename).read_bytes()==(OUT/(tag+'_repeat')/filename).read_bytes()
    pieces=[]
    total=0
    for tag in ('aug','bridge','fall'):
        a,n=audit(tag,'seq')
        total+=n
        pieces.append(a)
    summary=[]
    curves={}
    for key in pieces[0]['accounts']:
        sets=[p['accounts'][key] for p in pieces]
        rows=[r for u in sets for r in u['trades']]
        days=[x for u in sets for x in u['days']]
        curve=np.cumprod([1]+[1+d for _,d,_ in days])
        curves[key]=curve
        assert math.isclose(curve[-1],math.prod(1+r['net'] for r in rows))
        # Each segment restarts the normalized wallet, never the learning history.
        summary.append(dict(mode=key,n=len(rows),days=len(days),active=sum(n>0 for _,_,n in days),
            long=sum(r['d']==1 for r in rows),wins=sum(r['net']>0 for r in rows),
            aug=100*(sets[0]['cash']-1),sep1_20=100*(sets[1]['cash']-1),sep21_dec17=100*(sets[2]['cash']-1),
            net=100*(curve[-1]-1),day_close_dd=100*max(1-curve/np.maximum.accumulate(curve)),
            worst_mark=100*min(u['worst'] for u in sets),without_best=100*(math.prod(1+x for x in sorted(r['net'] for r in rows)[:-1])-1)))
    save('comparison.csv',summary)
    ml=[r for p in pieces for r in p['accounts']['ml_main']['trades']]
    save('ledger.csv',[dict(**r,entry_ny=stamps(r['entry'])['ny'],entry_kst=stamps(r['entry'])['kst'],
        exit_ny=stamps(r['exit'])['ny'],exit_kst=stamps(r['exit'])['kst']) for r in ml])
    matched=[r for p in pieces for r in p['matched'] if r['policy']=='ml_main']
    save('matched.csv',matched)
    print('signals',total,'split',Counter(r['name'] for r in ml))
    print('same entries mean bp',*[round(np.mean([x[k] for x in matched])*1e4,3) for k in ['fixed','trail']])
    for x in summary:
        if x['mode'].startswith('ml') or x['mode']=='rules_main':
            print(x['mode'],x['n'],x['long'],*[round(x[k],3) for k in ('aug','sep1_20','sep21_dec17','net','day_close_dd','worst_mark')])
    labels=[d for p in pieces for d,_,_ in p['accounts']['ml_main']['days']]
    save('daily.csv',[dict(day=d,**{k:round(100*(curves[k][i+1]-1),6) for k in ['rules_main','ml_main','ml_fixed','ml_high','ml_zero']}) for i,d in enumerate(labels)])
    draw(summary,curves,total)

def draw(summary,curves,total):
    names={'ml_main':'학습 모델 · 분할 추적','rules_main':'단순 규칙 · 분할 추적','ml_fixed':'학습 모델 · 고정 목표',
        'ml_high':'체결 비용 증가','ml_zero':'비용 미차감','ml_late':'5분 지연','ml_coins':'평일 코인','ml_stocks':'평일 주식 연계','ml_weekend':'주말 코인'}
    page="""<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>장중매매 검증</title><style>body{font:16px/1.6 system-ui;background:#edf1f6;color:#15253e;margin:3vw auto;max-width:1024px}
section{background:white;padding:3vw;margin:1em;border-radius:16px}div{overflow:auto}svg,table{width:100%;min-width:710px}
th,td{text-align:right;padding:.55em;border-bottom:1px solid #dde3ec;white-space:nowrap}th:first-child,td:first-child{text-align:left}
text{font:13px system-ui;fill:#456}b{margin-right:1em}small{color:#54617a}h1{line-height:1.25}</style>
<section><small>OKX · 2026년 8월 1일 – 12월 17일 · 뉴욕 거래일</small><h1>장중매매 모의계좌 검증</h1>
<p>매 거래일 이전에 끝난 사례만 학습했다. 과거 시세를 이용한 연구로 실계좌 거래는 없다.</p>"""
    page+=f'<p>기록한 후보 {total:,}건 · 평일 주식 연계 6종목과 코인 5종목 · 주말 코인만</p>'
    colors={'ml_main':'#007765','rules_main':'#9b4c1e','ml_high':'#4955ab'}
    page+=''.join(f'<b style="color:{c}">● {names[k]}</b>' for k,c in colors.items())
    page+='<div><svg viewBox="0 0 900 300">'
    low=min(min(curves[k]) for k in colors)-.006
    high=max(max(curves[k]) for k in colors)+.006
    def y(x):return 265-245*(x-low)/(high-low)
    for tick in range(math.ceil(low*100),int(high*100)+1):
        value=y(tick/100)
        page+=f'<text x="0" y="{value+4}">{tick-100}%</text><path d="M45 {value}H890" stroke="#dee3ed"/>'
    for k,c in colors.items():
        pts=' '.join(f'{45+i*845/(len(curves[k])-1):.1f},{y(v):.1f}' for i,v in enumerate(curves[k]))
        page+=f'<polyline points="{pts}" fill="none" stroke="{c}" stroke-width="2.4"/>'
    page+='<text x="45" y="290">8월 1일</text><text x="825" y="290">12월 17일</text></svg></div></section><section><h2>구간별 누적 수익률</h2>'
    page+='<div><table><tr><th>조건</th><th>거래</th><th>8월</th><th>9/1~20</th><th>9/21~12/17</th><th>전체</th><th>일 마감 낙폭</th></tr>'
    for k,n in names.items():
        x=next(v for v in summary if v['mode']==k)
        page+=f'<tr><td>{n}</td><td>{x["n"]}</td>'+''.join(f'<td>{x[field]:+.2f}%</td>' for field in ['aug','sep1_20','sep21_dec17','net','day_close_dd'])+'</tr>'
    page+='</table></div><p>평일·주말 분리 실험은 별도 계좌다. 비용은 편도 0.07%, 고비용은 0.10%다. 펀딩은 9월 21일 이후 공개값, 그 전에는 8시간마다 0.02% 지출로 가정했다. 일 마감 낙폭은 장중 손실을 모두 나타내지 않는다.</p></section></html>'
    (OUT/'report.html').write_text(page,encoding='utf8')

if __name__=='__main__':main()
