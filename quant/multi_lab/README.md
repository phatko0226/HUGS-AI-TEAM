# 세 자동매매 프로젝트와 OKX 연구 엔진 비교

기존 multi_ai를 그대로 두고 multi_lab에서 기존 신호·월별 모델·가상 체결을 불러온다. 세 프로젝트의 핵심 파일 12개를 아래 커밋으로 고정해 읽고 동작 원리를 독립적으로 구현했다. 각 프로그램을 통째로 실행하거나 공개 전략의 수익률을 비교한 실험은 아니다. 인증·실주문 경로는 없다.

## 구현 결정

| 참고 코드 | 기존 엔진과 차이 | 적용과 제한 |
|---|---|---|
| pysystemtrade | 여러 예측을 가중합하고 크기를 제한한 뒤 변동성에 맞춰 노출을 정한다. 우리 엔진은 후보 1개를 고른 뒤 거래 위험과 변동성으로 수량을 제한한다. | P는 선택된 방향과 5일·20일 수익률 및 20봉 추세가 일치하는 정도로 기존 수량의 50~100%만 사용한다. 세 입력은 각각 −1~1로 제한한다. 중복 레버리지는 허용하지 않는다. 단일 포지션이어서 다종목 분산 배수, 목표 수량 주변의 리밸런싱 완충 구간은 도입하지 않았다. |
| Freqtrade | 손절성 종료만 선별하고 방향별로 중단할 수 있다. 개별 종목의 마지막 청산도 확인한다. 기존 계좌에는 일 손실 한도만 있었다. | G는 청산한 종목에 8시간 재진입을 금지하고 직전 24시간에 같은 방향으로 손실 손절이 두 번 발생하면 해당 방향의 신규 진입을 중단한다. 청산 봉 마감부터 계산하며 조건이 풀리면 다시 허용한다. 음수인 일반 시간청산은 손절에 포함하지 않는다. |
| FreqAI | 학습·평가 기간을 나누고 최근 관측치에 높은 가중치를 줄 수 있다. | R은 월초 이전에 끝난 거래에 365일 반감기를 적용한다. 표본 개수 제한과 기존 평균 보정은 유지했다. 초기 성과 약화로 관찰 후보에서 제외했다. |
| Hummingbot | 체결량과 주문 상태를 확인하며 손절·추적·목표·시간 종료를 관리한다. 거래 수량별 평균 체결가는 여러 호가를 순서대로 소진해 계산한다. | H는 기존 절반 익절 후 다음 시간봉부터 남은 물량의 손절선을 체결 비용과 기발생 보유비를 고려한 가격까지 당긴다. 갭에서는 시가 청산이다. 별도 호가 검사기는 30초 초과, 역전, 호가 부족을 거부한다. 과거 호가가 없으므로 이 검사를 손익에 반영하지 않았다. |

각 수치와 결합 방법은 자체 연구 가설이다. B는 기존 불장단타왕 계열 단독 비교군으로 실제 트레이더의 실적이 아니다. BPGH에는 월별 모델 선별이 없다. PGH는 기존 멀티 모델 선별을 유지한다. 보호 규칙을 넣어도 과거 학습용 독립 계좌는 바꾸지 않아 실행 정책 차이를 비교할 수 있다.

## 두 기간의 누적 순수익률

2023-01-01~2025-05-31과 2025-06-01~2026-12-17 UTC를 각각 무포지션으로 시작했다. BTC·ETH·SOL·XRP·DOGE USDT 무기한의 1시간봉 250,440개로 4시간마다 판단했다. 최대 낙폭은 시간봉 종가 기준이다. 계좌 초기값 1, 동시 보유 1건, 레버리지 확대 없이 명목 비중 상한 25%다.

| 변형 | 앞 구간 | 최근 구간 | 최근 최대 낙폭 | 최근 고비용 |
|---|---:|---:|---:|---:|
| 기존 멀티 | +3.71% | +0.87% | 5.25% | −1.00% |
| P 수량 조정 | +3.39% | +0.68% | 4.48% | −0.92% |
| G 재진입 제한 | +4.48% | +2.33% | 4.14% | +0.45% |
| R 최근 실적 가중 | +1.96% | +2.42% | 5.22% | +0.51% |
| H 익절 후 보호 | +3.82% | +0.88% | 5.25% | −0.97% |
| PGH | +4.24% | +1.97% | 3.46% | +0.38% |
| PGRH | +0.56% | +1.82% | 3.75% | +0.36% |
| B 단독 | +3.79% | +6.38% | 1.63% | +4.90% |
| BPGH | +3.10% | +5.67% | 1.49% | +4.47% |

- 체결마다 수수료 0.05%와 미끄러짐 0.02%, 8시간마다 불리한 펀딩 0.02%를 가정했다. 고비용은 체결당 합계 0.10%, 펀딩 0.04%다. 실제 계정 등급이나 수수료 할인은 사용하지 않았다. 최근 G의 수수료만 차감한 수익률은 +3.96%, 모든 기본 비용 차감 후 +2.33%다. 최고 수익 거래 1건 제외 시 +1.19%다.
- 2026-09-16~12-17의 5종목 공개 펀딩률 1,395건을 별도 적용했다. 정산 시각의 시간봉 시가로 명목액을 근사하고 진입 시각과 같은 정산은 제외했다. 기존 멀티 +1.49%, G +1.52%, PGH +1.24%, B +3.87%다. 가장 최근 구간과 중복된다.
- 최근 G는 5종목을 하나씩 진입에서 제외해도 +1.10~+3.28%다. 시장 판단과 학습에서는 제외하지 않았다. 최근 수익을 14일 단위로 5,000회 재표집한 중앙 95% 범위는 G −5.03~+10.53%, PGH −4.40~+9.00%, B −1.08~+15.08%다. 모두 손실 가능성을 포함한다.
- 앞 구간에 진입을 한 시간 늦추면 G −0.28%, PGH −0.27%, B −0.40%다. 최근에는 각각 +3.57%, +3.20%, +3.24%다. 진입 시 신호가와 0.3% 이상 벌어지면 거절될 수 있어 체결 건수도 달라진다.
- 이미 확인한 기간에 추가 조합도 비교했다. 선택 편향이 남아 있어 실전 우위가 입증되지 않았다. 고정한 후보를 이후 새 시세에서 같은 조건으로 관찰하는 것이 타당하다.

## 1분봉 체결 재검증

702개 종목·시간 조합에서 OKX 1분봉 42,120개를 확보했다. 첫 60개 봉으로 해당 시간봉의 시가·고가·저가·종가가 일치하는지 확인하고 진입 전 가격 범위를 제외했다. 1·5·15분 뒤 해당 분 시가로 진입하며 보유 시간과 펀딩 경계는 시간봉 기준을 유지한다. 원장의 t는 해당 시간의 시작 시각이다. 실제 지연 시간을 더해야 분 단위 진입 시각이 된다. 분 단위 전략으로 다시 학습한 결과가 아니다.

B는 15분 지연 시 앞 구간 102건 +4.57%, 최근 66건 +10.16%다. 고비용에서는 +3.14%, +8.95%다. 최근 거래의 최고 수익 1건을 제외하면 +7.66%다. 반면 B 5분 지연 고비용은 앞 구간 −1.32%다.

최근 B 즉시 진입 97건과 지연 66건을 신호 시각·종목·방향·규칙으로 대조했다. 공통 62건의 로그수익률 합계는 양쪽 모두 약 +8.58%였다. 즉시 진입에만 있는 35건은 −2.39%, 지연 진입에만 있는 4건은 +1.10%다. 앞 구간 공통 97건은 +4.11%에서 +3.97%로 감소했다. 지연 조건에서 진입가 제한과 보유 상태가 달라지면서 거래 구성도 달라졌다. 로그수익률 합계는 단순 누적 수익률과 다르다. 15분이라는 시간 자체의 효과로 단정할 수 없다.

## 재현과 관찰

quant에서 기존 multi_ai_v1의 시간봉, v2.json 및 v2_history.json과 pair_sept, pair_oct, pair_early, pair_nov, pair_gap, public_v3의 종목별 펀딩 파일을 사용했다. 원본 데이터와 거래 내역은 Git에 포함하지 않는다. 원본 파일이 없으면 재현하려면 해당 시점의 로컬 연구 보관본이 필요하다.

~~~sh
python -m unittest discover
python -m multi_lab.study compare
python -m multi_lab.study repeat
python -m multi_lab.audit
python -m multi_lab.latency --warm
python -m multi_lab.match
python -m multi_lab.report
python -m multi_lab.observe --probe
python -m multi_lab.observe
~~~

기존 멀티 및 B 거래 원장 일치, 월별 모델 재계산, 128개 조건 재실행 결과의 바이트 일치, 한 시간 지연 관찰 모드와 시뮬레이션의 종료 거래 902건 일치를 확인했다. 마지막 봉의 강제 종료는 제외했다. 48개 분 단위 지연 조건은 별도 파일 latency.csv에 기록했다.

observe는 base, G, PGH, B, BPGH를 각각 별도 가상 계좌에서 한 시간 지연으로 관찰한다. --loop는 단일 프로세스로 실행하며 로컬 출력 폴더 verify/multi_lab에 STOP 파일을 두면 종료한다. 누락 시각에 신규 신호를 소급 집행하지 않는다. 분 단위 지연은 과거 데이터 전용이다. --probe는 OKX 공개 호가에서 당시 최소 계약 수량으로 양방향의 가상 평균가와 중간가 차이를 확인한다. 한 시점의 소액 측정이므로 실제 주문 규모의 체결 품질을 보증하지 않는다.

## 검토한 원본 파일

### pst-group/pysystemtrade

- [systems/forecast_combine.py](https://github.com/pst-group/pysystemtrade/blob/bbf5cf823e16be1cca27493a94099eb8cf33f6e7/systems/forecast_combine.py#L135-L169)
- [systems/positionsizing.py](https://github.com/pst-group/pysystemtrade/blob/bbf5cf823e16be1cca27493a94099eb8cf33f6e7/systems/positionsizing.py#L113-L133)
- [systems/portfolio.py](https://github.com/pst-group/pysystemtrade/blob/bbf5cf823e16be1cca27493a94099eb8cf33f6e7/systems/portfolio.py#L139-L155)
- [systems/forecast_scale_cap.py](https://github.com/pst-group/pysystemtrade/blob/bbf5cf823e16be1cca27493a94099eb8cf33f6e7/systems/forecast_scale_cap.py#L60-L74)

### freqtrade/freqtrade

- [freqtrade/plugins/protections/stoploss_guard.py](https://github.com/freqtrade/freqtrade/blob/89e96f99854710a884bd9b82ac4ce62fe6083de7/freqtrade/plugins/protections/stoploss_guard.py#L45-L78)
- [freqtrade/plugins/protections/cooldown_period.py](https://github.com/freqtrade/freqtrade/blob/89e96f99854710a884bd9b82ac4ce62fe6083de7/freqtrade/plugins/protections/cooldown_period.py#L29-L45)
- [freqtrade/freqai/data_kitchen.py](https://github.com/freqtrade/freqtrade/blob/89e96f99854710a884bd9b82ac4ce62fe6083de7/freqtrade/freqai/data_kitchen.py#L316-L419)
- [freqtrade/optimize/analysis/lookahead.py](https://github.com/freqtrade/freqtrade/blob/89e96f99854710a884bd9b82ac4ce62fe6083de7/freqtrade/optimize/analysis/lookahead.py#L67-L84)

### hummingbot/hummingbot

- [hummingbot/strategy_v2/executors/position_executor/position_executor.py](https://github.com/hummingbot/hummingbot/blob/3351adad0a09f6a57a202219d3e52fe794672421/hummingbot/strategy_v2/executors/position_executor/position_executor.py#L461-L479)
- [hummingbot/strategy_v2/controllers/directional_trading_controller_base.py](https://github.com/hummingbot/hummingbot/blob/3351adad0a09f6a57a202219d3e52fe794672421/hummingbot/strategy_v2/controllers/directional_trading_controller_base.py#L185-L195)
- [hummingbot/core/data_type/order_book.pyx](https://github.com/hummingbot/hummingbot/blob/3351adad0a09f6a57a202219d3e52fe794672421/hummingbot/core/data_type/order_book.pyx#L341-L371)
- [hummingbot/strategy_v2/executors/position_executor/data_types.py](https://github.com/hummingbot/hummingbot/blob/3351adad0a09f6a57a202219d3e52fe794672421/hummingbot/strategy_v2/executors/position_executor/data_types.py#L33-L52)
