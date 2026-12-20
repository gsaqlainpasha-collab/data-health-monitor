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
T2 = "2026-01-01T00:02:00Z"

class InputOrderTests(unittest.TestCase):
    def test_descending_export_explicit(self):
        rows = [{"t":T1},{"t":T0}]
        self.assertEqual(audit(rows,"t")["out_of_order"],1)
        result = audit(rows,"t",input_order="descending")
        self.assertEqual(result["status"],"PASS")
        self.assertEqual(result["input_order"],"descending")

    def test_descending_still_detects_reversal(self):
        r = audit([{"t":T1},{"t":T0},{"t":T2}],"t",input_order="descending")
        self.assertEqual(r["out_of_order"],1)
        self.assertEqual(r["status"],"WARN")

    def test_duplicates_and_gaps_unchanged(self):
        r = audit([{"t":T2},{"t":T2},{"t":T0}],"t",input_order="descending")
        self.assertEqual(r["duplicate_timestamps"],1)
        self.assertEqual(r["gaps_over_limit"],1)

    def test_grouped_order(self):
        rows = [{"t":t,"g":g} for t in (T1,T0) for g in ("a","b")]
        self.assertEqual(audit(rows,"t",group_by="g",input_order="descending")["status"],"PASS")

    def test_invalid_order(self):
        with self.assertRaises(ValueError):
            audit([],"t",input_order="automatic")

    def test_sqlite_descending(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"events.db"
            with sqlite3.connect(p) as c:
                c.execute("create table events(id integer primary key,t text)")
                c.executemany("insert into events(t) values (?)",[(T0,),(T1,)])
            before = p.read_bytes()
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = main(["sqlite",str(p),"--table","events","--order-by","id",
                             "--timestamp","t","--input-order","descending"])
            self.assertEqual(code,0)
            self.assertEqual(json.loads(output.getvalue())["input_order"],"descending")
            self.assertEqual(before,p.read_bytes())

if __name__ == "__main__":
    unittest.main()
