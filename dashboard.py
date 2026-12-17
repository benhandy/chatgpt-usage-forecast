"""Serve a private, loopback-only credit planning dashboard."""
import argparse
import csv
import json
import secrets
import sys
from datetime import date, datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from backtest import score_cycle
from forecast import DAY, EXAMPLES, add_source_arguments, csv_days, fmt, read_usage, validate_days
from planner import Workspace, teams_by_day

WEB = Path(__file__).resolve().parent / "web"
ASSETS = {"/": ("index.html", "text/html"), "/style.css": ("style.css", "text/css"),
          "/app.js": ("app.js", "text/javascript")}
ERRORS = (ValueError, KeyError, OSError, csv.Error, OverflowError, RecursionError)


def load(args, later=False):
    plan, cutoff, values, label = read_usage(args)
    if args.demo and later:
        cutoff = date(2025, 4, 22)
        values = validate_days(csv_days(EXAMPLES / "follow-up.csv"), plan.start, cutoff)
    detail = EXAMPLES / "teams.csv" if args.demo else args.teams
    return Workspace(plan, cutoff, values, label, teams_by_day(detail, plan, values), args.demo)


def history(work):
    if not work.demo and work.days:
        return None
    p = work.plan
    if len(work.values) <= p.window and not work.demo:
        return None
    values = work.values
    if work.demo:
        values = validate_days(csv_days(EXAMPLES / "backtest-daily-credits.csv"), p.start, p.end + DAY)
    total, cost, _, count, eligible, scores = score_cycle(p, values)
    return dict(total=fmt(total), cost=fmt(cost), count=count, eligible=eligible,
                rows=[[name, fmt(sum(v["errors"])/count), v["warnings"],
                       v["false_warnings"], v["missed_overages"]] for name, v in scores.items()])


class Dashboard(HTTPServer):
    def refresh(self):
        self.version = secrets.token_hex(16)
        self.work = None
        self.work = load(self.args)
        self.loaded = datetime.now(timezone.utc).isoformat()

    def get_request(self):
        sock, addr = super().get_request()
        sock.settimeout(5)
        return sock, addr


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, data, status=200, mime="application/json"):
        if not isinstance(data, bytes):
            data = json.dumps(data, default=str, allow_nan=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; "
                         "base-uri 'none'; form-action 'none'; object-src 'none'")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def allowed(self):
        return (self.headers.get_all("Host") == [self.server.host]
                and self.headers.get("Sec-Fetch-Site", "none") in ("none", "same-origin"))

    def do_GET(self):
        if self.headers.get_all("Host") != [self.server.host]:
            return self.reply({}, 403)
        if self.path not in ASSETS:
            return self.reply({}, 404)
        name, mime = ASSETS[self.path]
        self.reply((WEB/name).read_bytes(), mime=mime)

    def do_POST(self):
        server = self.server
        if (not self.allowed() or self.headers.get_all("Origin") != ["http://"+server.host]
                or self.headers.get_content_type() != "application/json"):
            return self.reply({}, 403)
        try:
            size = int(self.headers.get("Content-Length", "-1"))
            if not 0 < size <= 2_000_000:
                return self.reply({}, 413)
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError("Invalid request.")
            if self.path == "/refresh":
                server.refresh()
            work = server.work
            if work is None:
                return self.reply({"error": "Refresh failed. Check the source and refresh again."}, 503)
            if self.path not in ("/refresh", "/load") and data.get("version") != server.version:
                return self.reply({"error": "Source changed. Reload this page."}, 409)
            if self.path == "/compare":
                if data.get("later") and work.demo:
                    work = load(server.args, True)
                return self.reply(work.compare(data.get("saved")))
            if self.path not in ("/refresh", "/load", "/model"):
                return self.reply({}, 404)
            model = work.evaluate(data.get("settings", {}))
            model.update(version=server.version, loaded=server.loaded,
                         replay=bool(server.args.as_of or work.demo))
            if self.path != "/model":
                model["history"] = history(work)
            self.reply(model)
        except ERRORS as err:
            msg = str(err) if isinstance(err, ValueError) and not isinstance(err, UnicodeError) else "Check source files and input format."
            self.reply({"error": msg}, 400)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    add_source_arguments(parser)
    parser.add_argument("--teams", type=Path, help="optional date,team,credits CSV")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if args.demo and (args.plan or args.as_of or args.teams):
        parser.error("Demo uses fixed inputs.")
    if not args.demo and not args.plan:
        parser.error("Set --plan with --csv or --api.")
    try:
        with Dashboard(("127.0.0.1", args.port), Handler) as server:
            server.args = args
            server.host = f"127.0.0.1:{server.server_port}"
            server.refresh()
            print(f"Open http://{server.host}/ • Ctrl+C to stop", flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        return 0
    except ERRORS as err:
        print(f"Dashboard unavailable: {err}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
