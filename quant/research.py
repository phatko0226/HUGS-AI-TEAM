"""Offline research only. Never routes orders. Prices in USDT."""
import json
import math
import subprocess
import observe

H = 3600000
VERSION = "retest-1h-v2"
SOURCES = (
    ("불장단타왕", "A7YcQvgkVZc", 809, "돌파 지지 가설과 손절 거리별 비중"),
    ("워뇨띠 명칭 사용 채널", "x3TfwV2HecU", 326, "돌파 후 지지 확인"),
    ("완브로", "jYdCFgXJPI4", 0, "분할이나 배율로 손절을 대체하지 않음"),
    ("완브로", "eBE8zKbKpJI", 0, "박스 상단 돌파 후 내부 복귀 시 무효"),
    ("완브로", "FirZ81cYooQ", 0, "숏 예시의 반익 후 잔량 본절을 롱에 대칭 적용하는 연구 가정"),
    ("완브로", "Mzug6swJ9PI", 0, "반대 방향 경로 매매 배제"),
)
# Research choices, not the presenters' parameters.
MODEL = dict(version=VERSION, bar="1H", high_window=20, higher_bar="4H",
             trend="close > prior_ma25 > prior_ma50", risk_fraction=.0025,
             max_notional_fraction=.25, target_r=2, timeout_hours=12,
             first_r=1, partial=.5, history_from="2026-11-28",
             entry="previous breakout above 20 highs with above-median turnover; retest closes above",
             invalidate="retest low; no entry on close back inside or conflicting 4H alignment",
             exit="half at 1R, residual at entry or 2R, 12 closed hours maximum",
             unresolved=["profile anchors", "intrabar path", "actual funding and execution costs"],
             research_only=["1H and 4H windows","turnover proxy","position sizing","long symmetry","R multiples","timeout"],
             sources=SOURCES, mode="offline_mock_only")


def closed(rows, bar, now):
    step = observe.PERIODS[bar]*1000
    end = now//step*step
    return sorted((r for r in rows if int(r[0]) < end and r[8]=="1"),
                  key=lambda r:int(r[0]))


def decide(data, now):
    def hold(reason):
        return dict(action="HOLD", reason=reason)
    try:
        # Validate both snapshots exactly as in the public observer.
        hour = observe.measure(data["1H"], "1H", now)
        higher = observe.measure(data["4H"], "4H", now)
        rows = closed(data["1H"], "1H", now)
        prev = observe.measure(rows, "1H", now-H)
        for r in closed(data["4H"], "4H", now):
            t = int(r[0])
            if t < int(rows[0][0]):
                continue
            group = [x for x in rows if t <= int(x[0]) < t+4*H]
            if len(group)!=4:
                return hold("incomplete_overlap")
            values = (float(group[0][1]), max(float(x[2]) for x in group),
                      min(float(x[3]) for x in group), float(group[-1][4]))
            if values != tuple(map(float,r[1:5])) or any(
                    not math.isclose(sum(float(x[j]) for x in group),float(r[j]),rel_tol=1e-6,abs_tol=1e-6)
                    for j in (5,6,7)):
                return hold("inconsistent_timeframes")
        if not prev[4]:
            return hold("no_prior_breakout")
        level = max(float(r[2]) for r in rows[-22:-2])
        low = float(rows[-1][3])
        if hour[1] <= level:
            return hold("breakout_invalidated")
        if not low <= level:
            return hold("failed_or_missing_retest")
        if not higher[1] > higher[7] > higher[8] or hour[1] <= hour[7] or hour[3]:
            return hold("conflicting_context")
        if not low < hour[1] or hour[1]-low < math.ulp(hour[1]):
            return hold("invalid_stop")
        return dict(action="WATCH_LONG", reason="breakout_retest", level=level,
                    stop=low, close=hour[1], higher_end=higher[0])
    except (KeyError, IndexError, TypeError, ValueError, ArithmeticError):
        return hold("missing_stale_or_invalid")


def capture(db, symbol, now, fetch=observe.get_rows):
    """One immutable decision per closed hour. Reads public candle data only."""
    if symbol not in observe.SYMBOLS:
        raise ValueError("unknown symbol")
    end = now//H*H
    key = VERSION, symbol, end
    db.execute("""CREATE TABLE IF NOT EXISTS research_decisions(
        version TEXT,symbol TEXT,end_ms INTEGER,body TEXT NOT NULL,
        PRIMARY KEY(version,symbol,end_ms))""")
    sql = "SELECT body FROM research_decisions WHERE version=? AND symbol=? AND end_ms=?"
    existing = db.execute(sql,key).fetchone()
    if existing:
        return json.loads(existing[0])
    try:
        data = {bar:fetch(symbol,bar) for bar in ("1H","4H")}
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError):
        data = {}
    result = dict(model=MODEL, symbol=symbol, end_ms=end, **decide(data,now))
    with db:
        db.execute("INSERT OR IGNORE INTO research_decisions VALUES (?,?,?,?)",
                   (*key,json.dumps(result,allow_nan=False,ensure_ascii=False)))
    return json.loads(db.execute(sql,key).fetchone()[0])


def mock_order(decision, entry, open_ms):
    """Requires the immediate next open in a historical replay."""
    if (decision.get("action")!="WATCH_LONG" or open_ms!=decision.get("end_ms")
            or decision.get("model",{}).get("version")!=VERSION):
        return None
    stop = decision["stop"]
    if not math.isfinite(entry) or not 0 < stop <= decision["level"] < entry:
        return None
    risk = entry-stop
    return dict(entry=entry, stop=stop, first=entry+MODEL["first_r"]*risk, target=entry+MODEL["target_r"]*risk,
                fraction=min(MODEL["max_notional_fraction"],MODEL["risk_fraction"]*entry/risk))
