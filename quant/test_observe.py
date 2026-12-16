import sqlite3
import unittest
from unittest.mock import patch
import observe as obs


def candles(bar):
    step = obs.PERIODS[bar] * 1000
    end = NOW // step * step
    return [[str(end-i*step),"10","11","9","10","1","1","10",str(int(i>0))]
            for i in range(102)]


NOW = 1800000000000


class Checks(unittest.TestCase):
    def test_partial_excluded(self):
        rows = candles("5m")
        rows[0][4] = "2000"
        self.assertEqual(obs.measure(rows,"5m",NOW)[1],10)

    def test_recovery(self):
        rows = candles("5m")
        rows[1][3] = "8"
        self.assertEqual(obs.measure(rows,"5m",NOW)[3],1)

    def test_break_and_turnover(self):
        rows = candles("5m")
        rows[1][2:5] = ["12","9","12"]
        self.assertEqual(obs.measure(rows,"5m",NOW)[4],0)
        rows[1][7] = "20"
        self.assertEqual(obs.measure(rows,"5m",NOW)[4],1)

    def test_bad_data(self):
        for field, value in [(4,"nan"),(7,"-1"),(3,"13"),(0,"1"),(8,"?")]:
            rows = candles("5m")
            rows[1][field] = value
            with self.assertRaises(ValueError):
                obs.measure(rows,"5m",NOW)

    def test_gaps_and_duplicates(self):
        rows = candles("5m")
        for sample in (rows[2:],rows[:8]+rows[9:],rows+[rows[1]]):
            with self.assertRaises(ValueError):
                obs.measure(sample,"5m",NOW)

    def test_atomic_batch(self):
        db = sqlite3.connect(":memory:")
        def broken(symbol,bar):
            return [] if symbol == "SOL" else candles(bar)
        with self.assertRaises(ValueError):
            obs.collect(db,NOW,broken)
        self.assertEqual(db.execute("SELECT count(*) FROM observations").fetchone()[0],0)

    def test_repeat(self):
        db = sqlite3.connect(":memory:")
        self.assertEqual(obs.collect(db,NOW,lambda s,b:candles(b)),16)
        self.assertEqual(obs.collect(db,NOW+2,lambda s,b:self.fail()),0)

    @patch("observe.subprocess.run")
    def test_url(self,run):
        run.return_value.stdout = b'{"code":"0","data":[]}'
        obs.get_rows("BTC","1H")
        self.assertEqual(run.call_args.args[0][-1],
                         "https://www.okx.com/api/v5/market/candles?instId=BTC-USDT-SWAP&bar=1H&limit=110")
        with self.assertRaises(ValueError):
            obs.get_rows("BTC","1H&extra=1")
        self.assertEqual(run.call_count,1)


if __name__ == "__main__":
    unittest.main()
