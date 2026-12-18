"""Build a self-contained local comparison without third-party scripts."""
import csv,json
from .study import OUT

NAMES={'base':'기존 멀티','G':'재진입 제한','PGH':'수량·재진입·익절 보호','B':'불장단타왕 계열 단독','BPGH':'단독 + 보호 규칙'}
COLORS=['#8b97ab','#087a63','#2674be','#c75b12','#9458a5']

def page():
    study=json.loads((OUT/'compare.json').read_text())
    extra=list(csv.DictReader((OUT/'latency.csv').open(encoding='utf-8-sig')))
    body="""<!DOCTYPE html><html lang="ko"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>OKX · 자동매매 재검증</title>
<style>
body{font:16px/1.65 system-ui,sans-serif;color:#152641;background:#f0f4f8;margin:0}
main{max-width:980px;margin:auto;padding:3vw}section{background:white;border-radius:14px;padding:2em;margin:1em 0}
h1,h2{line-height:1.3} h3{margin:2em 0 .6em} small{color:#475872}
table{border-collapse:collapse;width:100%;white-space:nowrap}td,th{text-align:right;border-bottom:1px solid #d9e3eb;padding:.55em}
td:first-child,th:first-child{text-align:left}div{overflow:auto}.loss{color:#ba3737}.gain{color:#09745b}
svg{width:100%;min-width:530px}text{font:13px sans-serif;fill:#53637a}b{margin-right:1.3em;display:inline-block}
@media(max-width:600px){section{padding:1em}body{font-size:14px}}
</style><main><small>OKX · 5종목 · 연구용 모의계좌</small>
<h1>어떤 변경이 수익과 낙폭을 개선했나</h1>
<p>재진입 제한은 두 구간의 기본 비용 조건에서 기존 멀티보다 높은 수익과 낮은 낙폭을 기록했다. 독립된 새 표본에서의 수익은 아직 확인되지 않았다.</p>"""
    def pct(x):
        x=float(x)
        return f'<td class="{"loss" if x<0 else "gain"}">{x:+.2f}%</td>'
    for period,title in [('recent','2025.06.01 – 2026.12.17'),('early','2023.01.01 – 2025.05.31')]:
        rows={(x['plan'],x['scenario']):x for x in study['summary'] if x['period']==period}
        body+='<section><h2>'+title+'</h2><p>누적 순수익률 · 기간별 초기 자산 100 기준</p>'
        body+=''.join(f'<b style="color:{c}">● {NAMES[k]}</b>' for k,c in zip(NAMES,COLORS))
        body+='<div><svg viewBox="0 0 900 305" role="img" aria-label="전략별 누적 수익률 추이">'
        series=[[100*(value-1) for t,value in study['curves'][period+'/'+k+'/normal']['curve']] for k in NAMES]
        lo=min(map(min,series))-.5
        hi=max(map(max,series))+.5
        def y(p):return 275-250*(p-lo)/(hi-lo)
        for v in range(int(lo),int(hi)+1):
            if v%2:continue
            col='#b4bfd0' if v==0 else '#edf0f4'
            body+=f'<text x="4" y="{y(v)+4}">{v}%</text><path d="M45 {y(v)} H890" stroke="{col}"/>'
        for a,c in zip(series,COLORS):
            pts=' '.join(f'{45+845*i/len(a):.1f},{y(v):.1f}' for i,v in enumerate([0]+a))
            body+=f'<polyline points="{pts}" stroke="{c}" stroke-width="1.7" fill="none"/>'
        body+=f'<text x="45" y="298">{title[:10]}</text><text x="810" y="298">{title[-10:]}</text></svg></div>'
        body+='<div><table><tr><th>방식</th><th>거래</th><th>기본 비용</th><th>낙폭 크기</th><th>고비용</th><th>최대 이익 1건 제외</th></tr>'
        for k,name in NAMES.items():
            a=rows[k,'normal']
            body+=f'<tr><td>{name}</td><td>{a["n"]}</td>'+pct(a['net'])+f'<td>{a["dd"]:.2f}%</td>'+pct(rows[k,'stress']['net'])+pct(a['without_best'])+'</tr>'
        body+='</table></div><h3>진입 지연에 따른 누적 순수익률</h3><div><table><tr><th>기본 비용</th><th>즉시</th><th>1분</th><th>5분</th><th>15분</th><th>60분</th></tr>'
        for k in ('base','G','PGH','B'):
            body+='<tr><td>'+NAMES[k]+'</td>'+pct(rows[k,'normal']['net'])
            body+=''.join(pct(r['net']) for r in extra if r['period']==period and r['plan']==k and r['stress']=='False')
            body+=pct(rows[k,'delay']['net'])+'</tr>'
        body+='</table></div><small>지연 시 신호가와 차이가 큰 주문은 거절되며 거래 수와 다음 진입 기회도 달라진다.</small></section>'
    body+='<p>기본 비용은 체결당 수수료 0.05%와 미끄러짐 0.02%, 8시간당 펀딩 0.02% 가정. 고비용은 체결당 합계 0.10%와 8시간당 0.04%. 최대 낙폭은 시간봉 종가 기준. 과거 자료를 재사용했으며 실계좌 수익이 아니다.</p></main></html>'
    (OUT/'report.html').write_text(body,encoding='utf8')

if __name__=='__main__':page()
