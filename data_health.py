"""Read-only data stream health checks for CSV and SQLite."""
import argparse
import csv
import json
import math
import re
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

VERSION = "0.2.1"


def parse_timestamp(value):
    """Accept ISO 8601 timestamps with explicit UTC offset only."""
    if not isinstance(value, str):
        raise ValueError("timestamp must be a string")
    result = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    if result.tzinfo is None:
        raise ValueError("timestamp must include timezone")
    return result.astimezone(timezone.utc)


class StreamAudit:
    """Accumulate one stream without retaining source rows."""

    def __init__(self, numeric, input_order="ascending"):
        self.input_order = input_order
        self.numeric = tuple(numeric)
        self.counts = dict(rows=0, invalid_timestamps=0, duplicate_timestamps=0,
                           out_of_order=0, gaps_over_limit=0,
                           invalid_numeric={k: 0 for k in self.numeric})
        self.seen = set()
        self.previous = None

    def add(self, row, timestamp):
        c = self.counts
        c["rows"] += 1
        for key in self.numeric:
            try:
                if not math.isfinite(float(row[key])):
                    raise ValueError("non-finite")
            except (TypeError, ValueError, KeyError, IndexError, OverflowError):
                c["invalid_numeric"][key] += 1
        try:
            t = parse_timestamp(row[timestamp])
        except (TypeError, ValueError, KeyError, IndexError, OverflowError):
            c["invalid_timestamps"] += 1
            return
        if t in self.seen:
            c["duplicate_timestamps"] += 1
        self.seen.add(t)
        if self.previous is not None:
            wrong_direction = (t < self.previous if self.input_order == "ascending"
                               else t > self.previous)
            c["out_of_order"] += wrong_direction
        self.previous = t

    def report(self, max_gap, as_of=None, max_age=None):
        counts = self.counts.copy()
        ordered = sorted(self.seen)
        earliest = ordered[0] if ordered else None
        latest = ordered[-1] if ordered else None
        largest_gap = None
        for a, b in zip(ordered, ordered[1:]):
            gap = (b-a).total_seconds()
            counts["gaps_over_limit"] += gap > max_gap
            largest_gap = gap if largest_gap is None else max(gap, largest_gap)
        unhealthy = (not counts["rows"] or any(counts[k] for k in
                     ("invalid_timestamps","duplicate_timestamps","out_of_order","gaps_over_limit"))
                     or any(counts["invalid_numeric"].values()))
        result = dict(status="WARN" if unhealthy else "PASS", **counts,
                      first_timestamp=earliest.isoformat() if earliest else None,
                      last_timestamp=latest.isoformat() if latest else None,
                      largest_gap_seconds=largest_gap, max_gap_seconds=max_gap,
                      input_order=self.input_order)
        if as_of is not None:
            age = (as_of - latest).total_seconds() if latest is not None else None
            future_count = sum(t > as_of for t in ordered)
            freshness = ("MISSING" if age is None else "FUTURE" if future_count else
                         "STALE" if age > max_age else "FRESH")
            result.update(as_of=as_of.isoformat(), max_age_seconds=max_age,
                          age_seconds=age, future_unique_timestamps=future_count,
                          freshness=freshness)
            if freshness != "FRESH":
                result["status"] = "WARN"
        return result


def audit(rows, timestamp, numeric=(), max_gap=60.0, *, group_by=None,
          expected_groups=(), as_of=None, max_age=None, input_order="ascending"):
    """Audit a single stream or independently audit named groups.

    A fixed as_of timestamp makes freshness checks reproducible.
    """
    if input_order not in ("ascending", "descending"):
        raise ValueError("input order must be ascending or descending")
    if not math.isfinite(max_gap) or max_gap <= 0:
        raise ValueError("max gap must be positive and finite")
    if (as_of is None) != (max_age is None):
        raise ValueError("as-of and max-age must be supplied together")
    if max_age is not None and (not math.isfinite(max_age) or max_age <= 0):
        raise ValueError("max age must be positive and finite")
    if as_of is not None:
        as_of = parse_timestamp(as_of) if isinstance(as_of, str) else as_of
        if not isinstance(as_of, datetime) or as_of.utcoffset() is None:
            raise ValueError("as-of must include timezone")
        as_of = as_of.astimezone(timezone.utc)
    if not group_by:
        if expected_groups:
            raise ValueError("expected groups require group-by")
        accumulator = StreamAudit(numeric, input_order)
        for row in rows:
            accumulator.add(row, timestamp)
        return accumulator.report(max_gap, as_of, max_age)
    groups = {g: StreamAudit(numeric, input_order) for g in expected_groups}
    missing_group_rows = total_rows = 0
    for row in rows:
        total_rows += 1
        try:
            group = row[group_by]
        except (KeyError, IndexError):
            group = None
        if group is None or not isinstance(group, str) or not group.strip():
            missing_group_rows += 1
            continue
        if group not in groups:
            groups[group] = StreamAudit(numeric, input_order)
        groups[group].add(row, timestamp)
    reports = [{"group": group, **accumulator.report(max_gap, as_of, max_age)}
               for group, accumulator in sorted(groups.items())]
    warning_groups = sum(report["status"] == "WARN" for report in reports)
    return dict(status="WARN" if warning_groups or missing_group_rows or not total_rows else "PASS",
                rows=total_rows, group_by=group_by, group_count=len(reports),
                warning_groups=warning_groups, missing_group_rows=missing_group_rows,
                input_order=input_order,
                groups=reports)

def validate_columns(columns, required):
    missing = sorted(set(required) - set(columns or ()))
    if missing:
        raise ValueError("missing required columns: " + ", ".join(missing))
    if len(columns) != len(set(columns)):
        raise ValueError("duplicate column names")


def run_csv(path, args, required):
    with Path(path).open(newline="", encoding="utf-8-sig") as source:
        reader = csv.DictReader(source, strict=True)
        validate_columns(reader.fieldnames, required)
        def checked_rows():
            for row in reader:
                if None in row or any(value is None for value in row.values()):
                    raise ValueError(f"malformed CSV row at line {reader.line_num}")
                yield row
        return audit(checked_rows(), **audit_options(args))


def quote_identifier(name):
    if not name or "\x00" in name:
        raise ValueError("invalid identifier")
    return '"' + name.replace('"', '""') + '"'


def run_sqlite(path, args, required):
    # URI mode=ro prevents creation or modification of source database.
    uri = Path(path).resolve().as_uri() + "?mode=ro"
    connection = sqlite3.connect(uri, uri=True)
    try:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA query_only=ON")
        table = quote_identifier(args.table)
        # Only ordinary tables, not views or virtual tables.
        entry = connection.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (args.table,)
        ).fetchone()
        if not entry or not entry[0] or re.match(r"\s*CREATE\s+VIRTUAL\s+TABLE", entry[0], re.I):
            raise ValueError("expected an ordinary SQLite table")
        cursor = connection.execute(f"SELECT * FROM {table} LIMIT 0")
        validate_columns([d[0] for d in cursor.description], required + [args.order_by])
        cols = ", ".join(quote_identifier(k) for k in dict.fromkeys(required))
        order = quote_identifier(args.order_by)
        direction = "DESC" if args.input_order == "descending" else "ASC"
        rows = connection.execute(f"SELECT {cols} FROM {table} ORDER BY {order} {direction}")
        return audit(rows, **audit_options(args))
    finally:
        connection.close()


def audit_options(args):
    return dict(timestamp=args.timestamp, numeric=args.numeric, max_gap=args.max_gap,
                group_by=args.group_by, expected_groups=args.expect_group,
                as_of=args.as_of, max_age=args.max_age, input_order=args.input_order)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=VERSION)
    parser.add_argument("source", choices=("csv", "sqlite"))
    parser.add_argument("path")
    parser.add_argument("--timestamp", required=True, help="timestamp column")
    parser.add_argument("--numeric", nargs="*", default=[], help="numeric columns")
    parser.add_argument("--max-gap", type=float, default=60, help="maximum gap in seconds")
    parser.add_argument("--input-order", choices=("ascending", "descending"),
                        default="ascending", help="expected timestamp ordering; SQLite also sorts its order-by column in this direction")
    parser.add_argument("--group-by", help="text column containing a stream identifier")
    parser.add_argument("--expect-group", action="append", default=[],
                        help="expected group identifier; repeat as needed")
    parser.add_argument("--as-of", help="fixed timezone-aware ISO 8601 freshness reference")
    parser.add_argument("--max-age", type=float, help="maximum age of latest timestamp in seconds")
    parser.add_argument("--table", help="SQLite table")
    parser.add_argument("--order-by", help="SQLite stable insertion-order column")
    args = parser.parse_args(argv)
    try:
        if not math.isfinite(args.max_gap) or args.max_gap <= 0:
            raise ValueError("max gap must be positive and finite")
        if len(args.numeric) != len(set(args.numeric)):
            raise ValueError("duplicate numeric columns")
        if args.expect_group and (not args.group_by or any(not g.strip() for g in args.expect_group)):
            raise ValueError("expected groups require group-by and nonblank identifiers")
        if len(args.expect_group) != len(set(args.expect_group)):
            raise ValueError("duplicate expected groups")
        required = [args.timestamp] + args.numeric + ([args.group_by] if args.group_by else [])
        if args.source == "sqlite":
            if not args.table or not args.order_by:
                raise ValueError("SQLite requires --table and --order-by")
            result = run_sqlite(args.path, args, required)
        else:
            if args.table or args.order_by:
                raise ValueError("--table and --order-by are SQLite only")
            result = run_csv(args.path, args, required)
    except (OSError, ValueError, sqlite3.Error, csv.Error) as exc:
        print(json.dumps({"status": "ERROR", "error": str(exc)}))
        return 2
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
