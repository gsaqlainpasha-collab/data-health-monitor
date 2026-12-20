# Contributing to Data Health Monitor

Thanks for helping improve this early-stage, dependency-free data integrity tool.
Useful feedback is welcome from developers and data users; you do not need to write code.

## Five-minute first-use evaluation

1. Clone or download the repository using the README instructions.
2. Confirm that Python 3.10 or newer is installed.
3. Run `python3 dashboard.py` and open http://127.0.0.1:8766. Select **Use example CSV**, then **Run audit**. The included synthetic example should flag one stale stream.
4. Alternatively, run the CLI: `python3 data_health.py csv examples/events.csv --timestamp timestamp --numeric value --max-gap 60`. It should produce a PASS report and exit code 0.
5. If you have a suitable **non-sensitive** CSV, try it locally. Choose a timestamp column with explicit timezones, specify a threshold appropriate to the data, and select the source order (oldest/newest first). Use a safe snapshot for SQLite.
6. Tell us what happened: operating system, Python version, what you tried, which checks helped, problems encountered, and one improvement you would value.

A successful example run is a smoke test, not evidence of production deployment.
There is no requirement to use real data, give a positive review, star the repo, or submit a contribution.

## Reporting a problem

Use the bug report template in [Issues](https://github.com/gsaqlainpasha-collab/data-health-monitor/issues).
Provide the smallest synthetic example that reproduces the issue, the relevant command or dashboard settings,
expected versus observed behavior, and the version.

Never attach credentials, private datasets, customer records, broker logs, private file paths, or proprietary code.
The JSON report may contain group identifiers and timestamps; inspect and redact before sharing.
If a real-data problem cannot be safely reproduced with synthetic values, describe it at a high level instead.

## Contributing code

- Check for existing issues before starting.
- Keep changes focused on one behavior; open an issue first for substantial design changes.
- Preserve the standard-library-only architecture and read-only source handling.
- Add or update unit tests, including edge cases and expected failure outcomes.
- Run `python3 -m unittest discover -s tests -v`.
- Update the README or other relevant documentation when behavior changes.
- Explain limitations and tradeoffs in the pull request. All changes are subject to maintainer review.
- Respect the existing MIT license; submit only changes you have the right to contribute.

## Project scope

This is a local data diagnostic, not a hosted monitoring platform or a certification of data truth.
The dashboard currently supports UTF-8 CSV up to 2 MiB. The SQLite CLI requires a stable,
unique order column. Keep automated reports and feedback accurate, and distinguish actual
observations from synthetic fixtures, experiments, and proposed features.
