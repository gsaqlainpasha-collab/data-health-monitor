# Data Health Monitor

A small dependency-free Python tool to check timestamped CSV files and SQLite
tables before downstream analysis. It includes a command-line interface and a
local CSV dashboard. Useful for sensor logs, API feeds, and other periodically
recorded data.

## Quick start

Requires Python 3.10+. No dependencies or external network access.

Clone the repository (or use GitHub's Code → Download ZIP option and extract it):

```sh
git clone https://github.com/gsaqlainpasha-collab/data-health-monitor.git
cd data-health-monitor
```

Run the commands below from the repository directory.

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

## Local browser dashboard (v0.3.0)

Start a private, dependency-free CSV audit interface:

```sh
python3 dashboard.py
```

Open **http://127.0.0.1:8766** in your browser. Select a UTF-8 CSV file (up to
2 MiB), choose the timestamp and optional numeric columns, and configure
grouping, gap, ordering and freshness checks. The example button loads the
included synthetic sensor CSV. Download results as JSON if needed.

The dashboard calls the same Python audit engine over loopback. It binds
only to 127.0.0.1, verifies Host, Origin and a local session token for requests,
has no external dependencies or outbound network requests, and does not
write uploaded CSV data to disk. The selected CSV is held in browser/server
memory while processing. It is intended for individual local use—not for
public internet exposure, multi-user operation or sensitive production files
without appropriate safeguards. Dashboard uploads currently support CSV only;
use the CLI for SQLite. Reports can contain source identifiers and timestamps.

Use `python3 dashboard.py --port 8767` if the default port is occupied.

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

New users and contributors are welcome. Try the example first, then audit a
non-sensitive CSV or a local database snapshot. Share actionable observations
through [GitHub Issues](https://github.com/gsaqlainpasha-collab/data-health-monitor/issues),
including when the tool works well and when it does not.

Read [CONTRIBUTING.md](CONTRIBUTING.md) for a five-minute evaluation checklist,
privacy guidance, and how to submit a patch. Do not share sensitive production
logs or database files.

## Roadmap

Potential future enhancements: configurable schedules, bounded-memory
aggregation, and machine-readable per-check severity.

## Release history

- v0.3.0: loopback-only browser dashboard with CSV upload, configuration, summary, and JSON export.

- v0.2.1: explicit newest-first and oldest-first ordering validation.

- v0.2.0: independent source grouping, expected-source checks, fixed-reference
  freshness, malformed CSV detection, and expanded automated tests.
- v0.1.0: initial CSV and read-only SQLite checks.

## License

MIT.
