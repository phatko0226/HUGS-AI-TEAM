"""Cross-check saved source links and replay a held-out signal via the public adapter offline."""
import csv, hashlib, json, sqlite3, sys
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
import research as q, replay_research as rp, observe
root=Path(sys.argv[1])
report=Path(sys.argv[2])
result=json.loads(report.read_text("utf8"))
assert result["model"]==json.loads(json.dumps(q.MODEL))
with (root/"세채널_통합근거.csv").open(encoding="utf-8-sig") as f:
    source={(r[2],r[5]):r for r in list(csv.reader(f))[1:]}
for channel,k,t,_ in q.SOURCES:
    row=source[k,str(t)]
    assert channel.startswith(row[0]) and row[-1].endswith(f"v={k}&t={t}s")
    meta=json.loads((root/"caption_cache"/(k+".json")).read_text("utf8"))
    assert meta["date"] < q.MODEL["history_from"].replace("-","")
for symbol,periods in result["series"].items():
    for period in periods:
        prev=-1
        for tr in period["trades"]:
            assert rp.utc(period["start"])<=tr["time"]<=tr["exit_hour"]<rp.utc(period["end_exclusive"])
            assert prev<tr["time"]
            prev=tr["exit_hour"]
            assert tr["fraction"]<=q.MODEL["max_notional_fraction"]
            assert tr["fraction"]*(1-tr["stop"]/tr["entry"])<=q.MODEL["risk_fraction"]+1e-10
        for sc in period["scenarios"]:
            assert sc==rp.stats(period["trades"],sc["fee_bp_side"],sc["slippage_bp_side"])
tr=result["series"]["BTC"][-1]["trades"][0]
t=tr["time"]
a=rp.load(root/"BTC_1H.csv")
def run(a):
    before=[x for x in a if int(x[0])<t]
    data={"1H":before[-110:],"4H":rp.group4(before)[-110:]}
    def response(argv,**kw):
        assert argv[-1].startswith(observe.ENDPOINT+"?instId=BTC-USDT-SWAP")
        bar="1H" if "bar=1H" in argv[-1] else "4H"
        return SimpleNamespace(stdout=json.dumps(dict(code="0",data=data[bar][::-1])))
    with closing(sqlite3.connect(":memory:")) as db,patch("observe.subprocess.run",side_effect=response):
        choice=q.capture(db,"BTC",t)
        assert q.capture(db,"BTC",t+1)==choice
        assert db.execute("SELECT count(*) FROM research_decisions").fetchone()==(1,)
        return choice
decision=run(a)
assert decision==run([r for r in a if int(r[0])<t])
assert decision["level"]==tr["level"]
for k,v in q.mock_order(decision,tr["entry"],t).items():assert tr[k]==v
print(decision["symbol"],t,decision["action"],decision["reason"],decision["stop"])
print(hashlib.sha256(report.read_bytes()).hexdigest())
