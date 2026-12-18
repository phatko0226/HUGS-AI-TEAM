"""Audit saved ledgers and write a public summary without market data."""
import json,sys,hashlib,math,csv
from pathlib import Path
from pair_validation import PERIODS,day,utc
def summary(rows):
    eq=peak=1.
    dd=0.
    for x in rows:
        eq*=1+x['net']
        peak=max(eq,peak)
        dd=max(dd,1-eq/peak)
    def cost(bp):
        return (math.prod(1+x['gross']-x['funding']-bp*x['cost']/7 for x in rows)-1)*100
    return [len(rows),sum(x['net']>0 for x in rows),cost(0),cost(7),cost(10),dd*100,
            sum(x['reason']=='stale_mark' for x in rows)]
def verify(root):
    data=(root/'pair_check.json').read_bytes()
    assert data==(root/'pair_check_repeat.json').read_bytes()
    o=json.loads(data)
    assert list(o)==[s for s,e in PERIODS]
    for start,end in PERIODS:
        assert len(o[start])==24
        for k,s in o[start].items():
            prev=-1
            for x in s['trades']:
                assert prev<x['t'] and utc(start)<=x['t']<=x['exit']<utc(end)
                assert day(x['t'])==day(x['exit']) and x['side'] in (1,-1)
                assert x['weight']<=.25 and x['risk']*x['weight']<=.002500001
                assert abs(x['net']-(x['gross']-x['funding']-x['cost']))<1e-12
                prev=x['exit']
            assert (s['worst'] or 0)>-1
            n,w,g,p,c,d,st=summary(s['trades'])
            assert n==s['n'] and w==s['wins'] and abs(p-(s['net'] or 0))<1e-8 and abs(d-(s['dd'] or 0))<1e-8
    digest=hashlib.sha256(data).hexdigest()
    return o,digest
def write(root,dest):
    o,digest=verify(root)
    lines=['# 김직선과 불장단타왕의 조건별 비교','', '수익성 검증 미통과. 11종목의 2026년 11월 1~14일과 11월 17일~12월 17일 UTC 구간을 사용했다. 11월 15~16일은 두 번째 시세 묶음의 준비 기간이다. 다섯 구간을 독립 재생한 뒤 수익률을 복리로 연결했다. 0bp도 추정 펀딩을 반영하며 같은 거래와 수량으로 편도 비용만 바꿨다. 최대 낙폭은 거래 종료 시점 잔고를 기준으로 한다. 무거래는 — 로 표시했다.','',
    '실제 트레이더의 수익은 확인되지 않았다. 자동 자막의 오인식, 차트의 재량 작도, 세션 차이, 호가와 미체결 때문에 재현에 한계가 있다. 기간 일부는 앞선 연구에서도 사용했다.','',
    '## 조건과 출처','',
    '- kim은 김직선의 [1분 되돌림](https://www.youtube.com/watch?v=dzF9cCAW1OE&t=244s), [밴드](https://www.youtube.com/watch?v=t800Joz9GHw&t=92s), [장 초반 재시험](https://www.youtube.com/watch?v=RdkmKqMpKuM&t=237s)을 국면별로 적용한다.',
    '- bul은 불장단타왕의 [1분봉 마감과 거래량](https://www.youtube.com/watch?v=Y1pC1ft8uf4&t=1922s), [과열 반응](https://www.youtube.com/watch?v=CJIHj9KGSSk&t=538s), 5분봉 이평 재시험을 사용한다.',
    '- joint는 김직선의 밴드 또는 장 초반 5분봉 조건에 불장단타왕의 1분봉 거래량·꼬리 확인을 추가했다. 해당 5분의 극값을 만든 1분봉 거래량을 그 5분이 시작되기 전 20분 중앙값과 비교한다. 1.5배 이상, 꼬리 40% 이상, 시가 회복은 연구자 설정이다.',
    '- box는 [미장 개장 전후 30분 박스](https://www.youtube.com/watch?v=eTFnJAZi6Tg&t=185s)와 [돌파 후 되돌림](https://www.youtube.com/watch?v=eTFnJAZi6Tg&t=550s)을 적용한다. 평일 UTC 14~15시 박스를 확정하고 이후 2시간 동안 경계 거절 후 중앙 복귀 또는 첫 재시험을 사용한다. 휴장·조기 종료일은 별도 반영하지 않았다. joint_plus는 이 박스에도 1분 확인을 적용한다.',
    '- scale은 [분할 정리](https://www.youtube.com/watch?v=A7YcQvgkVZc&t=578s)를 참고한 실험이다. 1R에서 25% 축소하고 반대 1분봉 마감 후 다음 시가에 잔량을 정리한다. 한 봉에서 목표가와 손절가에 동시에 닿으면 보수적으로 손절을 우선한다.',
    '- 모든 비교는 동시 한 포지션, 명목 노출 25% 이하, 거래당 위험 0.25% 이하, 일일 손실 1%에 대비해 한국시간 자정 전 종료와 0.1%p 여유를 사용했다. 7bp는 편도 수수료 5bp와 슬리피지 2bp 가정이다. 펀딩은 거래소 공개 요율과 당시 1분 시가로 추정했다. 거래 없는 마지막 분의 종가 평가 건수는 별도 표기했다. 실제 손실을 보장하는 한도는 아니다.',
    '- [기본 조건과 수치화 한계](STRATEGIES.md) · [재생 코드](pair_validation.py) · [감사 코드](pair_report.py)','']
    with (root/'pair_metrics.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.writer(f);w.writerow(['period','variant','n','wins','no_fee','net','stress','drawdown','stale'])
        for period in ['전체',*o]:
            lines+=['## '+period,'','|조건|방향|건수|순이익 건수|편도 0bp|7bp|10bp|최대 낙폭|무거래분 평가|','|---|---|---:|---:|---:|---:|---:|---:|---:|']
            for k in next(iter(o.values())):
                a=[x for t,v in o.items() if period in ('전체',t) for x in v[k]['trades']]
                n,wins,g,net,stress,dd,st=summary(a)
                w.writerow([period,k,n,wins,*([g,net,stress,dd] if n else ['']*4),st])
                side='숏' if k.endswith('-1') else '롱' if k.endswith('1') else '양방향'
                name=k.removesuffix('-1') if side=='숏' else k[:-1]
                stats=[f'{v:.3f}%' if n else '—' for v in (g,net,stress,dd)]
                lines.append('|'.join(['',name,side,str(n),str(wins),*stats,str(st),'']))
            lines.append('')
    lines+=['거래 원장 SHA256 '+digest,'','재현은 quant 폴더에서 아래 명령을 사용한다. 동일한 시점의 pair_nov와 public_v3 시세 묶음이 필요하다.','',
    '~~~powershell','python -B -m unittest discover','python -B pair_validation.py ../../verify ../../verify/pair_check.json','python -B pair_validation.py ../../verify ../../verify/pair_check_repeat.json','python -B pair_report.py ../../verify PAIR_RESULTS.md','~~~']
    dest.write_text('\n'.join(lines)+'\n',encoding='utf8')
if __name__=='__main__':write(Path(sys.argv[1]),Path(sys.argv[2]))
