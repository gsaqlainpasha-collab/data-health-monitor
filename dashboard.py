"""Local-only web interface for Data Health Monitor (standard library only)."""
import argparse
import csv
import io
import json
import math
import secrets
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from data_health import VERSION, audit, validate_columns

ROOT = Path(__file__).resolve().parent
MAX_CSV_BYTES = 2 * 1024 * 1024
MAX_BODY_BYTES = 12 * 1024 * 1024


def reader_for(text):
    if not isinstance(text, str) or len(text.encode("utf-8")) > MAX_CSV_BYTES:
        raise ValueError("CSV must be UTF-8 text no larger than 2 MiB")
    reader = csv.DictReader(io.StringIO(text.removeprefix("\ufeff"), newline=""), strict=True)
    headers = reader.fieldnames
    if not headers or any(not name.strip() for name in headers):
        raise ValueError("CSV must have nonempty column names")
    validate_columns(headers, [])
    return reader


def run_report(payload):
    if not isinstance(payload, dict):
        raise ValueError("Expected a JSON object")
    reader = reader_for(payload.get("csv"))
    timestamp = payload.get("timestamp")
    numeric = payload.get("numeric", [])
    group = payload.get("group_by") or None
    expected = payload.get("expected_groups", [])
    if not isinstance(timestamp, str) or not timestamp.strip():
        raise ValueError("Choose a timestamp column")
    if group is not None and not isinstance(group, str):
        raise ValueError("Invalid grouping column")
    for values in (numeric, expected):
        if (not isinstance(values, list) or
                any(not isinstance(v, str) or not v.strip() for v in values) or
                len(set(values)) != len(values)):
            raise ValueError("Column/group lists must contain unique nonempty text")
    if expected and not group:
        raise ValueError("Expected groups require a grouping column")
    validate_columns(reader.fieldnames, [timestamp] + numeric + ([group] if group else []))
    def positive(value, name):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            raise ValueError(f"{name} must be a positive finite number")
        return value
    gap = positive(payload.get("max_gap", 60), "Maximum gap")
    as_of = payload.get("as_of") or None
    age = payload.get("max_age")
    if as_of is not None and not isinstance(as_of, str):
        raise ValueError("Invalid freshness reference")
    if age is not None:
        age = positive(age, "Maximum age")
    def checked():
        for row in reader:
            if None in row or any(value is None for value in row.values()):
                raise ValueError(f"Malformed CSV row at line {reader.line_num}")
            yield row
    return audit(checked(), timestamp, numeric, gap, group_by=group,
                 expected_groups=expected, as_of=as_of, max_age=age,
                 input_order=payload.get("input_order", "ascending"))


def build_server(port=8766):
    token = secrets.token_urlsafe(24)
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass  # Never log uploaded contents or file names.

        def send_bytes(self, status, body, content_type):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy",
                             "default-src 'none'; style-src 'self'; script-src 'self'; connect-src 'self'; img-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
            self.end_headers()
            self.wfile.write(body)

        def send_json(self, status, data):
            self.send_bytes(status, json.dumps(data, allow_nan=False).encode("utf-8"),
                            "application/json; charset=utf-8")

        def host_allowed(self):
            return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

        def do_GET(self):
            if not self.host_allowed():
                return self.send_json(403, {"error": "Local access only"})
            assets = {"/": ("web/index.html", "text/html; charset=utf-8"),
                      "/style.css": ("web/style.css", "text/css; charset=utf-8"),
                      "/app.js": ("web/app.js", "text/javascript; charset=utf-8"),
                      "/example.csv": ("examples/grouped_events.csv", "text/csv; charset=utf-8")}
            if self.path == "/api/session":
                return self.send_json(200, {"token": token, "version": VERSION})
            if self.path not in assets:
                return self.send_json(404, {"error": "Not found"})
            name, mime = assets[self.path]
            return self.send_bytes(200, (ROOT / name).read_bytes(), mime)

        def do_POST(self):
            origin = f"http://127.0.0.1:{self.server.server_port}"
            if (not self.host_allowed() or self.headers.get("Origin") != origin or
                    not secrets.compare_digest(self.headers.get("X-Local-Token", ""), token)):
                return self.send_json(403, {"error": "Invalid local session"})
            if self.path not in ("/api/columns", "/api/audit"):
                return self.send_json(404, {"error": "Not found"})
            if self.headers.get("Content-Type", "").split(";")[0].strip() != "application/json":
                return self.send_json(415, {"error": "Expected JSON"})
            try:
                length = int(self.headers.get("Content-Length", "-1"))
            except ValueError:
                length = -1
            if length < 0 or length > MAX_BODY_BYTES:
                return self.send_json(413, {"error": "Request too large or missing length"})
            try:
                payload = json.loads(self.rfile.read(length))
                if not isinstance(payload, dict):
                    raise ValueError("Expected JSON object")
                if self.path == "/api/columns":
                    result = {"columns": reader_for(payload.get("csv")).fieldnames}
                else:
                    result = run_report(payload)
                return self.send_json(200, result)
            except (ValueError, TypeError, OverflowError, UnicodeError, csv.Error) as err:
                return self.send_json(400, {"error": str(err)})

    server = HTTPServer(("127.0.0.1", port), Handler)
    server.timeout = 1
    return server


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8766)
    args = parser.parse_args()
    with build_server(args.port) as server:
        print(f"Data Health Monitor {VERSION}: http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
