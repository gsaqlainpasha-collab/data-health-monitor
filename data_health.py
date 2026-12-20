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

VERSION = "0.1.0"


def parse_timestamp(value):
    """Accept ISO 8601 timestamps with explicit UTC offset only."""
    if not isinstance(value, str):
        raise ValueError("timestamp must be a string")
    result = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    if result.tzinfo is None:
        raise ValueError("timestamp must include timezone")
    return result.astimezone(timezone.utc)


def audit(rows, timestamp, numeric=(), max_gap=60.0):
    """Audit input order; retain only a set of distinct valid timestamps."""
    counts = dict(rows=0, invalid_timestamps=0, duplicate_timestamps=0,
                  out_of_order=0, gaps_over_limit=0, invalid_numeric={k: 0 for k in numeric})
    seen = set()
    previous = earliest = latest = None
    for row in rows:
        counts["rows"] += 1
        for key in numeric:
            try:
                if not math.isfinite(float(row[key])):
                    raise ValueError("non-finite")
            except (TypeError, ValueError, KeyError, OverflowError):
                counts["invalid_numeric"][key] += 1
        try:
            t = parse_timestamp(row[timestamp])
        except (TypeError, ValueError, KeyError, OverflowError):
            counts["invalid_timestamps"] += 1
            continue
        if t in seen:
            counts["duplicate_timestamps"] += 1
        seen.add(t)
        if previous is not None and t < previous:
            counts["out_of_order"] += 1
        previous = t
        earliest = t if earliest is None else min(earliest, t)
        latest = t if latest is None else max(latest, t)
    ordered = sorted(seen)
    gaps = [(b-a).total_seconds() for a,b in zip(ordered, ordered[1:])]
    counts["gaps_over_limit"] = sum(gap > max_gap for gap in gaps)
    unhealthy = (not counts["rows"] or any(counts[k] for k in
                 ("invalid_timestamps","duplicate_timestamps","out_of_order","gaps_over_limit"))
                 or any(counts["invalid_numeric"].values()))
    return dict(status="WARN" if unhealthy else "PASS", **counts,
                first_timestamp=earliest.isoformat() if earliest else None,
                last_timestamp=latest.isoformat() if latest else None,
                largest_gap_seconds=max(gaps, default=None),
                max_gap_seconds=max_gap)


def validate_columns(columns, required):
    missing = sorted(set(required) - set(columns or ()))
    if missing:
        raise ValueError("missing required columns: " + ", ".join(missing))
    if len(columns) != len(set(columns)):
        raise ValueError("duplicate column names")


def run_csv(path, args, required):
    with Path(path).open(newline="", encoding="utf-8-sig") as source:
        reader = csv.DictReader(source)
        validate_columns(reader.fieldnames, required)
        return audit(reader, args.timestamp, args.numeric, args.max_gap)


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
        rows = connection.execute(f"SELECT {cols} FROM {table} ORDER BY {order}")
        return audit(rows, args.timestamp, args.numeric, args.max_gap)
    finally:
        connection.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=VERSION)
    parser.add_argument("source", choices=("csv", "sqlite"))
    parser.add_argument("path")
    parser.add_argument("--timestamp", required=True, help="timestamp column")
    parser.add_argument("--numeric", nargs="*", default=[], help="numeric columns")
    parser.add_argument("--max-gap", type=float, default=60, help="maximum gap in seconds")
    parser.add_argument("--table", help="SQLite table")
    parser.add_argument("--order-by", help="SQLite stable insertion-order column")
    args = parser.parse_args(argv)
    try:
        if not math.isfinite(args.max_gap) or args.max_gap <= 0:
            raise ValueError("max gap must be positive and finite")
        if len(args.numeric) != len(set(args.numeric)):
            raise ValueError("duplicate numeric columns")
        required = [args.timestamp] + args.numeric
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
