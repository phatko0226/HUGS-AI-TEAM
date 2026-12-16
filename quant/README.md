# HUGS Quant · 공개 시세 연구

OKX의 BTC·ETH·SOL·XRP USDT 무기한 계약에서 마감된 5분·15분·1시간·4시간 봉을 읽습니다. 거래소 로그인이나 API 키가 필요 없습니다. 계좌 접근, 주문 전송, 포지션 관리 및 가상 체결 기능은 없습니다.

## 기록 기준

- [OKX 공개 캔들 API](https://www.okx.com/docs-v5/en/#order-book-trading-market-data-get-candlesticks)의 확정 표시가 있는 봉만 사용합니다. 종료 시각은 UTC 기준 유닉스 밀리초입니다.
- 직전 20봉 최저가를 밑돌았다가 그 위에서 끝나면 reclaimed, 직전 20봉 최고가를 웃도는 종가에 거래대금이 직전 20봉 중앙값을 넘으면 breakout으로 표시합니다.
- narrowing은 최근 확정봉을 제외한 직전 10봉의 고점이 그 앞 10봉보다 낮고 저점은 높은 경우입니다. z20은 최근 확정봉을 포함한 20개 종가의 표준점수이며 분산이 0이면 비워 둡니다.
- prior_ma25, prior_ma50, prior_vwma100은 최근 확정봉을 제외한 평균입니다. VWMA의 가중치는 계약 거래량입니다. turnover_multiple은 최근 거래대금과 이전 20봉 중앙값의 비율입니다.
- 각 조건은 관측용 정의입니다. 매매 수익이나 특정인의 실제 전략을 재현한다고 가정하지 않습니다.

## 로컬 점검

Python 3.9 이상과 curl이 필요합니다. quant 폴더에서 실행합니다.

    python3 -B -m unittest -v
    python3 -B observe.py
    python3 -B observe.py --export > observations.csv

첫 실행은 현재 시점의 16개 조합을 기록합니다. 같은 봉은 재저장하지 않습니다. 결측, 잘못된 가격, 시세 지연이 있으면 해당 실행의 새 기록 전체를 보류합니다. 다음 실행에서 최신 봉만 다시 확인하므로 장시간 중단 시 지나간 봉은 복구되지 않습니다.

## Linux에서 운영

Python 3, SQLite 모듈, curl, systemd 및 cloud-init이 있는 새 VM이 대상입니다. python3 -B build_cloud.py로 observer-cloud.yaml을 생성해 새 서버의 초기 설정에 사용합니다. 이 파일은 시세 코드와 서비스 및 타이머만 포함합니다. 생성기 자체는 서버를 신청하거나 비용을 결제하지 않습니다.

타이머는 부팅 후 약 1분에 시작합니다. 실행이 끝나면 약 1분 후 다시 확인하며, 저장된 마감 시각은 건너뜁니다. 서비스는 전용 동적 사용자로 실행하고 수신 포트를 열지 않습니다.

    systemctl is-enabled hugs-observer.timer
    systemctl is-active hugs-observer.timer
    sudo journalctl -u hugs-observer.service -n 15 --no-pager
    sudo sh -c 'cd /var/lib/hugs-observer && python3 -B /opt/hugs-observer/observe.py --export' > observations.csv

점검할 때는 첫 실행의 16행, 같은 마감 시각의 중복 여부, 다음 5분봉에서 4개 종목 추가 여부를 확인합니다. 대상 지역의 네트워크 정책이나 API 가용성에 따라 실패하면 로그에서 원인을 확인합니다.

    sudo systemctl disable --now hugs-observer.timer
    sudo systemctl stop hugs-observer.service

위 명령은 수집을 정지합니다. 기존 데이터베이스는 남습니다. 내보낸 자료와 계정 정보는 공개 저장소에 추가하지 않습니다.
