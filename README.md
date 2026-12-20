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

## Checks

- Missing or invalid timestamps, including timezone-naive timestamps
- Duplicate timestamps after UTC normalization
- Out-of-order observations in the supplied row order
- Gaps between distinct timestamps, using a configurable maximum
- Non-numeric and non-finite numeric values
- Missing required columns and empty datasets

## Limitations

This is an initial release, not a production monitoring service. It checks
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

Potential future enhancements: grouping by source, configurable schedules,
streaming aggregate mode, and machine-readable per-check severity.

## License

MIT.
