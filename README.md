# Data Health Monitor

A small dependency-free Python CLI to check timestamped CSV files and SQLite
tables before downstream analysis. Useful for sensor logs, API feeds, and
other periodically recorded data.

## Quick start

Requires Python 3.10+. No dependencies or network access.

```sh
python3 data_health.py csv examples/events.csv --timestamp timestamp --numeric value --max-gap 60
python3 -m unittest discover -s tests -v
```

For SQLite, supply an ordinary table and a stable, unique ordering column
(e.g. an ingestion ID):

```sh
python3 data_health.py sqlite events.db --table events --order-by id --timestamp timestamp --numeric value --max-gap 60
```

The CLI produces a JSON summary. Exit codes: 0 = pass; 1 = warning; 2 = error.
SQLite is opened read-only; CSV input is never modified. No source rows are
included in the JSON summary, although timestamps and column names are reported.

## Monitor multiple streams independently (v0.2.0)

Use a text identifier column to avoid false duplicate alerts when separate
sources produce events at the same timestamp. Each source has its own gaps,
order, duplicate, numeric and freshness results.

```sh
python3 data_health.py csv examples/grouped_events.csv --timestamp timestamp --numeric value --group-by source --expect-group sensor-a --expect-group sensor-b --as-of 2026-01-01T00:01:00Z --max-age 20
```

The included **synthetic** example returns WARN (exit code 1): sensor-a is
FRESH (0 seconds old) and sensor-b is STALE (30 seconds old). Both sources
were sampled at the same timestamps without triggering cross-source duplicate
alerts. This fixture does not represent production usage or adoption.

- Repeat `--expect-group` to identify streams that must appear; an absent
  expected stream reports WARN even without an input row.
- Unexpected but valid stream identifiers are audited normally, not rejected.
- Blank, missing or non-text identifiers are counted separately and trigger WARN.
- `--as-of` and `--max-age` must be supplied together; no implicit wall-clock
  reference is used. FRESH includes an age equal to the threshold.
- FUTURE indicates at least one distinct timestamp after the reference.
  MISSING indicates that no valid timestamp exists.
- Grouped output includes source identifiers and timestamp summaries, so review
  reports before sharing them externally.
- CSV rows with inconsistent field counts cause ERROR rather than silently
  skipping extra or missing fields.

## Newest-first exports (v0.2.1)

By default the timestamp order check expects oldest-first input. For exports
known to be newest-first, set `--input-order descending`:

```sh
python3 data_health.py csv recent_first.csv --timestamp timestamp --input-order descending
```

The CSV file order is preserved. SQLite scans the selected stable, unique
ordering column in the configured direction. Reversals relative to that
direction still warn, and duplicate and chronological gap checks are unchanged.
Set this option only when the export format is known; the monitor does not
infer ordering or certify the source's acquisition history.

## Checks

- Missing or invalid timestamps, including timezone-naive timestamps
- Duplicate timestamps after UTC normalization
- Out-of-order observations in the supplied row order
- Gaps between distinct timestamps, using a configurable maximum
- Non-numeric and non-finite numeric values
- Missing required columns and empty datasets

## Limitations

This is an early release, not a production monitoring service. It checks
one file/table per invocation. It does not understand market hours, planned
downtime, daylight-saving schedules, expected row frequency by entity, or
allowed duplicate events. Gap checks use sorted distinct timestamps; the
out-of-order check uses the actual input order. SQLite ordering must be stable
and unique for meaningful out-of-order results. Memory is O(number of distinct
timestamps). Use a safe snapshot for very large or busy production databases.
A WARN result is a signal to investigate, not proof that the underlying system
failed. A PASS is not a guarantee of data completeness or truth.

No external access, proprietary code, credentials, or real customer data are
included. The example data is synthetic.

## Contributing

Report reproducible defects with a small synthetic sample and expected output.
Do not share sensitive production logs or database files. Pull requests should
include tests and document any behavior changes.

## Roadmap

Potential future enhancements: configurable schedules, bounded-memory
aggregation, and machine-readable per-check severity.

## Release history

- v0.2.1: explicit newest-first and oldest-first ordering validation.

- v0.2.0: independent source grouping, expected-source checks, fixed-reference
  freshness, malformed CSV detection, and expanded automated tests.
- v0.1.0: initial CSV and read-only SQLite checks.

## License

MIT.
