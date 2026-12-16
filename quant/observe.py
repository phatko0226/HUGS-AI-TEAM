"""Closed-candle market observations. Standard library and curl only."""
import argparse
import csv
import json
import math
import sqlite3
import statistics
import subprocess
import sys
import time
from pathlib import Path

SYMBOLS = ("BTC", "ETH", "SOL", "XRP")
PERIODS = {"5m": 300, "15m": 900, "1H": 3600, "4H": 14400}
ENDPOINT = "https://www.okx.com/api/v5/market/candles"


def get_rows(symbol, bar):
    if symbol not in SYMBOLS or bar not in PERIODS:
        raise ValueError("unsupported market")
    url = f"{ENDPOINT}?instId={symbol}-USDT-SWAP&bar={bar}&limit=110"
    result = subprocess.run(
        ["curl", "-q", "-fsS", "--proto", "=https", "--max-time", "9", url],
        stdout=subprocess.PIPE, check=True, timeout=12,
    )
    response = json.loads(result.stdout)
    if response.get("code") != "0":
        raise ValueError("public data unavailable")
    return response["data"]


def measure(rows, bar, asof):
    step = PERIODS[bar] * 1000
    end = asof // step * step
    points = {}
    for r in rows:
        if len(r) != 9 or r[8] not in ("0", "1"):
            raise ValueError("unexpected candle format")
        if r[8] == "0":
            continue
        t = int(r[0])
        if t >= end:
            continue
        if t in points or t % step:
            raise ValueError("duplicate or misaligned candle")
        op, hi, lo, cl, vol, base, turnover = map(float, r[1:8])
        if not all(math.isfinite(x) for x in (op, hi, lo, cl, vol, base, turnover)):
            raise ValueError("non-finite value")
        if not (0 < lo <= min(op, cl) <= max(op, cl) <= hi and min(vol, base, turnover) >= 0):
            raise ValueError("invalid candle")
        points[t] = (hi, lo, cl, vol, turnover)
    try:
        candles = [points[t] for t in range(end - 101 * step, end, step)]
    except KeyError as exc:
        raise ValueError("missing or stale history") from exc
    h, l, c, v, q = zip(*candles)
    floor = min(l[-21:-1])
    ceiling = max(h[-21:-1])
    typical = statistics.median(q[-21:-1])
    if min(typical, sum(v[:-1]), q[-1]) <= 0:
        raise ValueError("no usable volume")
    deviation = statistics.pstdev(c[-20:])
    avg = statistics.mean(c[-20:])
    return (end, c[-1], q[-1] / typical, int(l[-1] < floor < c[-1]),
            int(c[-1] > ceiling and q[-1] > typical),
            int(max(h[-11:-1]) < max(h[-21:-11]) and min(l[-11:-1]) > min(l[-21:-11])),
            (c[-1]-avg)/deviation if deviation else None,
            statistics.mean(c[-26:-1]), statistics.mean(c[-51:-1]),
            sum(px*qty for px, qty in zip(c[:-1], v[:-1]))/sum(v[:-1]))


def collect(db, asof, fetch=get_rows):
    db.execute("""CREATE TABLE IF NOT EXISTS observations(
        symbol TEXT, bar TEXT, end_ms INTEGER, close REAL, turnover_multiple REAL,
        reclaimed INTEGER, breakout INTEGER, narrowing INTEGER, z20 REAL,
        prior_ma25 REAL, prior_ma50 REAL, prior_vwma100 REAL,
        PRIMARY KEY(symbol,bar,end_ms))""")
    batch = []
    for symbol in SYMBOLS:
        for bar, seconds in PERIODS.items():
            end = asof // (seconds*1000) * seconds*1000
            if db.execute("SELECT 1 FROM observations WHERE symbol=? AND bar=? AND end_ms=?",
                          (symbol, bar, end)).fetchone():
                continue
            batch.append((symbol, bar, *measure(fetch(symbol, bar), bar, asof)))
    with db:
        db.executemany("INSERT OR IGNORE INTO observations VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", batch)
    return len(batch)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", action="store_true", help="Print stored observations as CSV")
    args = parser.parse_args()
    path = Path("observations.sqlite")
    if args.export:
        db = sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True)
        cur = db.execute("SELECT * FROM observations ORDER BY end_ms,symbol,bar")
        writer = csv.writer(sys.stdout)
        writer.writerow(x[0] for x in cur.description)
        writer.writerows(cur)
        return
    now = int(time.time()*1000)
    db = sqlite3.connect(path)
    added = collect(db, now)
    print(json.dumps({"mode":"public-data-only","asof_ms":now,"new_rows":added,
                      "latest_close_ms":db.execute("SELECT max(end_ms) FROM observations").fetchone()[0]}))


if __name__ == "__main__":
    main()
