import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import json
import observe
import research as q
import replay_research as replay

H=q.H
NOW=440*H

def fixture():
    rows=[[str(i*H),str(i+100),str(i+102),str(i+99),str(i+101),"1","1","10","1"] for i in range(440)]
    rows[-2][2:5]=["550","537","548"]
    rows[-2][7]="50"
    rows[-1][1:5]=["548","549","538","545"]
    return {"1H":rows[-110:],"4H":replay.group4(rows)}

class TestResearch(unittest.TestCase):
    def test_public_adapter_restart(self):
        feed=fixture()
        def response(argv,**kwargs):
            bar="1H" if "bar=1H" in argv[-1] else "4H"
            self.assertIn(observe.ENDPOINT,argv[-1])
            return type("Reply",(),{"stdout":json.dumps(dict(code="0",data=feed[bar][::-1]))})
        with tempfile.TemporaryDirectory() as d, patch("observe.subprocess.run",side_effect=response) as run:
            p=Path(d)/"offline.sqlite"
            db=sqlite3.connect(p)
            result=q.capture(db,"BTC",NOW)
            db.close()
            self.assertEqual(result["action"],"WATCH_LONG")
            self.assertEqual(result["level"],539)
            self.assertEqual(len({x[0] for x in result["model"]["sources"]}),3)
            db=sqlite3.connect(p)
            self.assertEqual(result,q.capture(db,"BTC",NOW+10))
            self.assertEqual(run.call_count,2)
            db.close()
            order=q.mock_order(result,545,NOW)
            self.assertEqual(order["target"],559)
            self.assertIsNone(q.mock_order(result,545,NOW+H))
            self.assertIsNone(q.mock_order(result,538,NOW))

    def test_reject(self):
        for change in ("missing","stale","duplicate","misaligned","conflict","no_retest","bad"):
            feed=fixture()
            if change=="missing": del feed["4H"]
            if change=="stale": feed["1H"].pop()
            if change=="duplicate": feed["4H"].append(feed["4H"][-1])
            if change=="misaligned": feed["4H"][-1][0]=str(NOW-3*H)
            if change=="conflict": feed["4H"][-1][4]="544"
            if change=="no_retest": feed["1H"][-1][3]="541"
            if change=="bad": feed["1H"][-1][4]="nan"
            self.assertEqual(q.decide(feed,NOW)["action"],"HOLD",change)
        self.assertEqual(q.decide(fixture(),NOW+H)["action"],"HOLD")

    def test_no_future(self):
        feed=fixture()
        before=q.decide(feed,NOW)
        for bar in feed:
            feed[bar].append([str(NOW),"1","9999","1","500","1","1","20","1"])
        self.assertEqual(before,q.decide(feed,NOW))
        self.assertEqual(before,q.decide(feed,NOW+H-1))

    def test_risk(self):
        order=dict(stop=98,target=104)
        self.assertEqual(replay.exit_at(order,[[0,100,105,97,104]]),(0,98,"stop"))
        self.assertEqual(replay.exit_at(order,[[0,95,99,94,96]]),(0,95,"stop"))
        self.assertIsNone(replay.stats([],5,2)["return_pct"])
        self.assertLess(replay.stats([dict(fraction=.25,entry=100,exit=100)],5,2)["return_pct"],0)

    def test_partial_exit(self):
        order=dict(entry=100,stop=98,first=102,target=104)
        self.assertEqual(replay.exit_at(order,[[0,100,105,97,104]]),(0,98,"stop"))
        self.assertEqual(replay.exit_at(order,[[0,100,105,99,104]]),(0,101,"half_then_be_ambiguous"))
        self.assertEqual(replay.exit_at(order,[[0,101,103,101,102],[H,99,104,98,102]]),(H,100.5,"half_then_be"))
        self.assertEqual(replay.exit_at(order,[[0,101,105,101,104]]),(0,103,"target"))

    def test_old_overlap_and_volume(self):
        for col in (1,5,6,7):
            f=fixture()
            f["4H"][-12][col]=str(float(f["4H"][-12][col])+1)
            self.assertEqual(q.decide(f,NOW)["reason"],"inconsistent_timeframes")
