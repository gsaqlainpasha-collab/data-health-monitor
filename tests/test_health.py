import contextlib
import io
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from data_health import audit, main, parse_timestamp


class HealthTests(unittest.TestCase):
    def test_clean(self):
        r = audit([{"t":"2026-01-01T00:00:00Z","x":"1"},
                   {"t":"2026-01-01T00:00:30Z","x":"2"}], "t", ["x"])
        self.assertEqual(r["status"], "PASS")
        self.assertEqual(r["largest_gap_seconds"], 30)

    def test_duplicate_timezone_equivalence(self):
        r = audit([{"t":"2026-01-01T00:00:00Z"},
                   {"t":"2026-01-01T05:30:00+05:30"}], "t")
        self.assertEqual(r["duplicate_timestamps"], 1)

    def test_invalid(self):
        r = audit([{"t":"bad","x":"NaN"}, {"t":"2026-01-01T00:00:00","x":None}], "t", ["x"])
        self.assertEqual(r["invalid_timestamps"], 2)
        self.assertEqual(r["invalid_numeric"]["x"], 2)

    def test_gap_and_order(self):
        r = audit([{"t":"2026-01-01T00:02:00Z"},
                   {"t":"2026-01-01T00:00:00Z"}], "t")
        self.assertEqual(r["out_of_order"], 1)
        self.assertEqual(r["gaps_over_limit"], 1)

    def test_empty(self):
        self.assertEqual(audit([], "t")["status"], "WARN")

    def test_naive_rejected(self):
        with self.assertRaises(ValueError):
            parse_timestamp("2026-01-01T00:00:00")

    def invoke(self, args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(args)
        return code, json.loads(out.getvalue())

    def test_csv(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"sample.csv"
            p.write_text("t,x\n2026-01-01T00:00:00Z,7\n")
            code, result = self.invoke(["csv",str(p),"--timestamp","t","--numeric","x"])
            self.assertEqual((code,result["rows"]), (0,1))

    def test_missing_columns(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"sample.csv"
            p.write_text("a\n1\n")
            self.assertEqual(self.invoke(["csv",str(p),"--timestamp","t"])[0],2)

    def test_sqlite_read_only(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"sample.db"
            with sqlite3.connect(p) as c:
                c.execute('CREATE TABLE events(id INTEGER PRIMARY KEY, t TEXT, x REAL)')
                c.execute("INSERT INTO events VALUES(1,'2026-01-01T00:00:00Z',3)")
            before = p.read_bytes()
            code, result = self.invoke(["sqlite",str(p),"--table","events","--order-by","id","--timestamp","t","--numeric","x"])
            self.assertEqual((code,result["rows"]), (0,1))
            self.assertEqual(before,p.read_bytes())

    def test_sqlite_missing_does_not_create_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"missing.db"
            code, _ = self.invoke(["sqlite",str(p),"--table","events","--order-by","id","--timestamp","t"])
            self.assertEqual(code,2)
            self.assertFalse(p.exists())

    def test_invalid_gap(self):
        code, _ = self.invoke(["csv","not-needed","--timestamp","t","--max-gap","nan"])
        self.assertEqual(code,2)


if __name__ == "__main__":
    unittest.main()
