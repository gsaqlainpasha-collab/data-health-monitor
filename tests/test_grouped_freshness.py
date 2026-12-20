import contextlib
import io
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from data_health import audit, main

T0 = "2026-01-01T00:00:00Z"
T1 = "2026-01-01T00:00:30Z"
T2 = "2026-01-01T00:01:00Z"

class GroupTests(unittest.TestCase):
    def test_interleaved_sources(self):
        rows = [{"g":g,"t":t} for t in (T0,T1) for g in ("a","b")]
        r = audit(rows,"t",group_by="g")
        self.assertEqual(r["status"],"PASS")
        self.assertEqual(r["group_count"],2)
        self.assertTrue(all(x["duplicate_timestamps"] == 0 for x in r["groups"]))

    def test_gap_hidden_by_other_stream(self):
        rows = [{"g":"a","t":T0},{"g":"b","t":T1},{"g":"a","t":T2}]
        r = audit(rows,"t",max_gap=30,group_by="g")
        self.assertEqual(r["status"],"WARN")
        self.assertEqual(r["groups"][0]["gaps_over_limit"],1)

    def test_missing_expected_stream(self):
        r = audit([{"g":"a","t":T0}],"t",group_by="g",expected_groups=["a","b"])
        self.assertEqual(r["warning_groups"],1)
        self.assertEqual(r["groups"][1]["rows"],0)

    def test_missing_group(self):
        r = audit([{"g":"","t":T0}],"t",group_by="g")
        self.assertEqual(r["missing_group_rows"],1)
        self.assertEqual(r["status"],"WARN")

    def test_group_missing_column(self):
        r = audit([{"t":T0}],"t",group_by="g")
        self.assertEqual(r["missing_group_rows"],1)

    def test_stale_group(self):
        r = audit([{"g":"a","t":T0},{"g":"b","t":T2}],"t",group_by="g",as_of=T2,max_age=30)
        self.assertEqual([x["freshness"] for x in r["groups"]],["STALE","FRESH"])

    def test_freshness_boundary(self):
        r = audit([{"t":T1}],"t",as_of=T2,max_age=30)
        self.assertEqual(r["freshness"],"FRESH")
        self.assertEqual(r["status"],"PASS")

    def test_future(self):
        r = audit([{"t":T2}],"t",as_of=T1,max_age=30)
        self.assertEqual(r["freshness"],"FUTURE")
        self.assertEqual(r["future_unique_timestamps"],1)
        self.assertEqual(r["status"],"WARN")

    def test_missing_valid_timestamp(self):
        r = audit([{"t":"bad"}],"t",as_of=T2,max_age=30)
        self.assertEqual(r["freshness"],"MISSING")

    def test_freshness_requires_pair(self):
        with self.assertRaises(ValueError):
            audit([],"t",as_of=T0)

    def test_as_of_requires_timezone(self):
        with self.assertRaises(ValueError):
            audit([],"t",as_of="2026-01-01T00:00:00",max_age=60)

    def invoke(self,args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(args)
        return code,json.loads(out.getvalue())

    def test_malformed_csv(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"bad.csv"
            p.write_text("t,x\n"+T0+",1,2\n")
            code,r = self.invoke(["csv",str(p),"--timestamp","t"])
            self.assertEqual(code,2)
            self.assertEqual(r["status"],"ERROR")

    def test_sqlite_grouped(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"source.db"
            with sqlite3.connect(p) as c:
                c.execute("create table events(id integer primary key, source text, t text)")
                c.executemany("insert into events(source,t) values(?,?)",[("a",T0),("b",T0),("a",T2)])
            before = p.read_bytes()
            code,r = self.invoke(["sqlite",str(p),"--table","events","--order-by","id",
                                  "--timestamp","t","--group-by","source","--as-of",T2,"--max-age","30"])
            self.assertEqual(code,1)
            self.assertEqual(r["warning_groups"],1)
            self.assertEqual(before,p.read_bytes())

    def test_expected_group_requires_group_by(self):
        code,_ = self.invoke(["csv","unused","--timestamp","t","--expect-group","a"])
        self.assertEqual(code,2)

    def test_group_warning_propagates_numeric(self):
        r = audit([{"g":"a","t":T0,"x":"bad"}],"t",["x"],group_by="g")
        self.assertEqual(r["status"],"WARN")
        self.assertEqual(r["groups"][0]["invalid_numeric"]["x"],1)

if __name__ == "__main__":
    unittest.main()
