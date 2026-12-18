"""Verify a private local replay and export a compact, shareable summary."""
import collections,csv,json,sys,hashlib
from pathlib import Path
from portfolio import day,utc
from universe import MARKETS
def audit(file,repeat):
    raw=file.read_bytes()
    if raw!=repeat.read_bytes():raise ValueError("replay differs")
    obj=json.loads(raw)
    assert tuple(obj['markets'])==MARKETS
    worst=1
    for r in obj["series"]:
        base=r["costs"]["7"]
        previous=-1
        daily=collections.defaultdict(lambda:1)
        for tr in base["trades"]:
            t=tr["end"]
            assert previous<t<=tr["exit_bar"] and utc(r["start"])<=t<=tr["exit_bar"]<utc(r["end"])
            previous=tr["exit_bar"]
            assert day(t)==day(previous)
            assert 0<tr["weight"]<=.25 and tr["weight"]*abs(tr["stop"]/tr["entry"]-1)<=.0025000001
            daily[day(t)]*=1+tr["pct"]/100
        if daily:worst=min(worst,*daily.values())
        assert len(base["trades"])==base["n"]
        if base["trades"]:assert abs(100*(base["trades"][-1]["equity"]-1)-base["net"])<.00001
        for case in r["costs"].values():case.pop("trades",None)
    print("worst closed day",100*(worst-1))
    if worst<.99:raise ValueError("daily limit exceeded")
    obj["worst_closed_day_pct"]=100*(worst-1)
    obj["sha256"]=hashlib.sha256(raw).hexdigest()
    return obj
if __name__=="__main__":
    summary=audit(Path(sys.argv[1]),Path(sys.argv[2]))
    Path(sys.argv[3]).write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf8")
