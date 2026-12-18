"""Serve a private, loopback-only credit planning dashboard."""
import argparse
import gzip
from evidence.ingest import loads as strict_json
import csv
import json
import select
import socket
from evidence import tables
import secrets
import sys
import sqlite3
import time

from opportunities import service as inbox
from opportunities.upload import Expired, PreflightError, Uploads
from opportunities.intake import analyze
from lab.service import query as stress_query
from decisions.service import handle as replay
from ledger import read_ledger
from intelligence import directory, publish as report, transition, weekly_report
from operations import get, state_path, sync, transaction, utc
from datetime import date
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from backtest import score_cycle
from forecast import DAY, EXAMPLES, add_source_arguments, csv_days, fmt, read_usage, validate_days
from planner import Workspace, teams_by_day

WEB = Path(__file__).resolve().parent / "web"
ASSETS = {"/mark.svg": ("mark.svg", "image/svg+xml"), "/inter.woff2": ("inter.woff2", "font/woff2"),
          "/review.js": ("review.js", "text/javascript"),"/": ("index.html", "text/html"), "/style.css": ("style.css", "text/css"),
          "/app.js": ("app.js", "text/javascript")}
ASSETS["/june"] = ("decisions/index.html", "text/html")
ASSETS["/decisions/main.css"] = ("decisions/main.css", "text/css")
for module in ("app", "ui", "chart", "portfolio", "overview", "owners", "plans", "closing", "usage"):
    ASSETS[f"/decisions/{module}.js"] = (f"decisions/{module}.js", "text/javascript")

LAB = {"/lab": ("lab/index.html", "text/html"), "/lab/main.css": ("lab/main.css", "text/css")}
for module in ("app", "common", "year", "study", "timeline", "case", "blind", "evidence"):
    LAB[f"/lab/{module}.js"] = (f"lab/{module}.js", "text/javascript")
LAB["/home"] = ("home/index.html", "text/html")
LAB["/home/home.css"] = ("home/home.css", "text/css")
for module in ("geometry", "trail", "vitrine"):
    LAB[f"/home/{module}.js"] = (f"home/{module}.js", "text/javascript")
for layer in ("interior", "glass"):
    LAB[f"/home/{layer}.webp"] = (f"home/{layer}.webp", "image/webp")
LAB["/charges.csv"] = ("inbox/charges.csv", "text/csv")
for route in ("/workspace", "/inbox", "/demo"):
    LAB[route] = ("inbox/index.html", "text/html")
for module in ("app", "connected", "common", "views", "policy", "risk", "plan", "compare", "bill", "report", "importer", "guide", "rollout", "workspace", "earlier", "drivers", "link", "trial", "work", "outcome", "intake", "ordinary"):
    LAB[f"/inbox/{module}.js"] = (f"inbox/{module}.js", "text/javascript")
for style in ("main", "risk", "plan", "invoice", "workspace", "trial", "work", "outcome", "intake"):
    LAB[f"/inbox/{style}.css"] = (f"inbox/{style}.css", "text/css")
ASSETS.update(LAB)

ERRORS = (sqlite3.Error, ValueError, KeyError, OSError, csv.Error, OverflowError, RecursionError)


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


def budgets(args):
    return directory(EXAMPLES / 'budgets.json' if args.demo else args.budgets)


def publish(work, db, args):
    statement = read_ledger(EXAMPLES / 'statement.json' if args.demo else args.ledger)
    prior_path = EXAMPLES / 'prior.csv' if args.demo else args.prior
    prior = validate_days(csv_days(prior_path), work.plan.start-28*DAY, work.plan.start) if prior_path else []
    return dict(report(work, db, budgets(args), prior), statement=statement)


def refresh_source(args):
    return sync(state_path(args), lambda: load(args), lambda w, db: publish(w, db, args),
                context=secrets.token_hex(16))


def scheduled(args):
    while True:
        try:
            _, result, status = refresh_source(args)
            status["weekly_brief"] = result["weeklyKey"]
            print(json.dumps(status), flush=True)
            if not args.every:
                return 0
        except ERRORS as err:
            if not args.every:
                raise
            print(f"Sync unavailable: {err}", file=sys.stderr)
        time.sleep(args.every * 60)


class Dashboard(HTTPServer):
    db_path = None
    next_refresh = None

    def service_actions(self):
        if hasattr(self, "uploads"):
            self.uploads.expire()
        if self.next_refresh and time.monotonic() >= self.next_refresh:
            try:
                self.refresh()
            except ERRORS:
                print("Scheduled sync failed. Review source status.", file=sys.stderr)

    def current(self):
        if not self.work:
            return False
        if not (self.args.demo or self.args.as_of) and self.work.cutoff != utc().date():
            return False
        if self.db_path:
            with transaction(self.db_path) as db:
                status = get(db, "status", {})
                return not status.get("error") and status.get("success") == self.loaded
        return True

    def refresh(self):
        self.version = secrets.token_hex(16)
        self.work = None
        if self.db_path:
            try:
                self.work, self.extras, self.status = refresh_source(self.args)
                self.loaded = self.status['success']
            finally:
                if self.args.every:
                    self.next_refresh = time.monotonic() + self.args.every*60
        else:
            self.work = load(self.args)
            self.loaded = utc().isoformat()
            self.status, self.extras = {}, {}

    def get_request(self):
        sock, addr = super().get_request()
        sock.settimeout(5)
        return sock, addr


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, data, status=200, mime="application/json", compressed=False):
        if not isinstance(data, bytes):
            data = json.dumps(data, default=str, allow_nan=False).encode()
        self.send_response(status)
        if compressed:
            self.send_header("Content-Encoding", "gzip")
            self.send_header("Vary", "Accept-Encoding")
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
        if self.path not in ASSETS or (self.path in LAB and not self.server.args.demo):
            return self.reply({}, 404)
        name, mime = ASSETS[self.path]
        body = (WEB/name).read_bytes()
        if name == "inbox/index.html" and getattr(self.server.args, "opportunities", None):
            body = body.replace(b"<body>", b"<body data-configured>")
        if name == "inbox/index.html" and getattr(getattr(self.server, "portal", None), "operator", None):
            body = body.replace(b"<body>", b"<body data-pairing>")
        self.reply(body, mime=mime)

    def _disconnected(self):
        # A nonblocking peek never consumes the next byte. Only poll after
        # reading the whole request, and only for stateless local previews.
        sock = self.connection
        if not isinstance(sock, socket.socket):
            return False
        try:
            return bool(select.select([sock], [], [], 0)[0]) and not sock.recv(1, socket.MSG_PEEK)
        except (BlockingIOError, TimeoutError):
            return False
        except OSError:
            return True

    def do_POST(self):
        server = self.server
        if (not self.allowed() or self.headers.get_all("Origin") != ["http://"+server.host]
                or self.headers.get_content_type() != "application/json"):
            return self.reply({}, 403)
        try:
            size = int(self.headers.get("Content-Length", "-1"))
            if self.path == "/connected":
                if not server.args.demo or not 0 < size <= 1024 or len(self.headers.get_all('Content-Length')) != 1:
                    return self.reply({}, 403)
                try:
                    from connected.portal import Portal
                    message = strict_json(self.rfile.read(size).decode("utf-8"))
                    if not hasattr(server, 'portal'):
                        server.portal = Portal()
                    return self.reply(server.portal.respond(message))
                except Exception:
                    return self.reply({"error": "Review unavailable. Check the source or request a new code."}, 400)
            opportunity = self.path in ("/opportunities", "/example-data", "/intake")
            limit = 24_000_000 if opportunity and server.args.demo else 2_000_000
            if not 0 < size <= limit:
                return self.reply({}, 413)
            raw = self.rfile.read(size)
            data = strict_json(raw.decode("utf-8")) if opportunity else json.loads(raw)
            if not isinstance(data, dict):
                raise ValueError("Invalid request.")
            if opportunity:
                if not server.args.demo or not server.db_path:
                    return self.reply({}, 404)
                if self.path == "/intake":
                    return self.reply(analyze(data))
                file = None if self.path == "/example-data" else getattr(server.args, 'opportunities', None)
                if not hasattr(server, 'uploads'):
                    server.uploads = Uploads()
                path = server.db_path.with_name('imports.sqlite3' if file or 'upload' in data or data.get('op') in ('preflight','onboard')
                                                else 'opportunities.sqlite3')
                try:
                    if data.get("op") == "onboard":
                        with tables.watching(self._disconnected):
                            tables.checkpoint()
                            result = inbox.query(path, data, file, server.uploads)
                            tables.checkpoint()
                    else:
                        result = inbox.query(path, data, file, server.uploads)
                    # Only the actor-free first read is large. The immutable book is
                    # revalidated before reuse. Never cache browser uploads or rules here.
                    encodings = self.headers.get("Accept-Encoding", "").lower().split(",")
                    if (data == {"op":"list"} and len(result["rows"]) >= 500
                            and "gzip" in (part.strip() for part in encodings)):
                        cached = getattr(server, "compressed", None)
                        if cached is None or cached[0] is not result["rows"]:
                            payload = json.dumps(result, allow_nan=False, separators=(",",":"))
                            cached = result["rows"], gzip.compress(payload.encode(), compresslevel=1, mtime=0)
                            server.compressed = cached
                        return self.reply(cached[1], compressed=True)
                    return self.reply(result)
                except tables.Disconnected:
                    return
                except Expired:
                    return self.reply({"expired": True}, 400)
                except PreflightError as exc:
                    return self.reply({"error": "File rejected.", "hint": exc.hint}, 400)
                except (KeyError, ValueError, TypeError, UnicodeError, AttributeError, IndexError,
                        ArithmeticError, OSError, RecursionError, sqlite3.Error):
                    return self.reply({"error": "Unavailable evidence or expired decision. Check the input and refresh."}, 400)
            if self.path == "/stress":
                if not server.args.demo or not server.db_path:
                    return self.reply({}, 404)
                try:
                    return self.reply(stress_query(server.db_path.parent.parent / 'stress', data))
                except (KeyError, TypeError, AttributeError, IndexError, ArithmeticError):
                    return self.reply({"error": "Invalid experiment input."}, 400)
            if self.path == "/replay":
                if not server.args.demo or not server.db_path:
                    return self.reply({}, 404)
                try:
                    return self.reply(replay(server.db_path.with_name('northstar.sqlite3'), data))
                except (KeyError, TypeError, AttributeError, IndexError, ArithmeticError):
                    return self.reply({"error": "Check the scenario fields and try again."}, 400)
            if self.path == "/refresh" or not hasattr(server, "work"):
                server.refresh()
            work = server.work
            if self.path == "/status":
                return self.reply(dict(current=server.current(), version=server.version,
                                       automatic=bool(server.next_refresh)))
            if not server.current():
                return self.reply({"error": "Source stale, changed or unavailable. Refresh before making a decision."}, 503)
            if self.path not in ("/refresh", "/load") and data.get("version") != server.version:
                return self.reply({"error": "Source changed. Reload this page."}, 409)
            if self.path == "/brief" and server.db_path:
                if data.get('archive'):
                    with transaction(server.db_path) as db:
                        return self.reply(dict(text=get(db, server.extras["weeklyKey"])))
                return self.reply(dict(text=weekly_report(work, server.extras["week"], data.get("settings"),
                                                          data.get("owner"), data.get("review"))))
            if self.path == "/issue" and server.db_path:
                with transaction(server.db_path) as db:
                    status = get(db, 'status', {})
                    if status.get('error') or status.get('success') != server.loaded:
                        raise ValueError("Stale snapshot. Refresh first.")
                    result = transition(work, db, budgets(server.args), data.get('id'), data.get('state'))
                server.extras.update(result)
                return self.reply(result)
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
                model.update(audit=server.status, **server.extras)
            self.reply(model)
        except ERRORS as err:
            if self.path in ("/opportunities", "/example-data", "/intake"):
                return self.reply({"error": "Invalid local request."}, 400)
            msg = str(err) if isinstance(err, ValueError) and not isinstance(err, UnicodeError) else "Check source files and input format."
            self.reply({"error": msg}, 400)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    add_source_arguments(parser)
    parser.add_argument("--teams", type=Path, help="optional date,team,credits CSV")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--prior", type=Path, help="28 complete days before the cycle for spike checks")
    parser.add_argument("--ledger", type=Path, help="provider records and invoice statement")
    parser.add_argument("--budgets", type=Path, help="department budgets and local owners")
    parser.add_argument("--sync", action="store_true", help="validate and store one snapshot without a web server")
    parser.add_argument("--every", type=int, metavar="MINUTES", help="repeat in this foreground process")
    parser.add_argument("--dry-run", action="store_true", help="preview sync schedule without reading data")
    parser.add_argument('--opportunities', type=Path, help='private normalized file for /inbox only with --demo')
    parser.add_argument('--reviews', type=Path, help='private operator policy for one-use Workspace pairings')
    args = parser.parse_args()
    if args.reviews and (not args.demo or args.sync or args.every or args.opportunities):
        parser.error('Use --reviews with a standalone --demo workspace.')
    if args.opportunities and (not args.demo or args.sync or args.every):
        parser.error('Use --opportunities with --demo only, without scheduled refresh.')
    args.retry = True
    if args.budgets and not args.teams:
        parser.error("--budgets requires --teams.")
    if args.every is not None and args.every < 1:
        parser.error("Use an interval of at least one minute.")
    if args.demo and (args.plan or args.as_of or args.teams or args.budgets or args.ledger or args.prior):
        parser.error("Demo uses fixed inputs.")
    if not args.demo and not args.plan:
        parser.error("Set --plan with --csv or --api.")
    try:
        if args.dry_run:
            print("Run immediately", f"then every {args.every} minutes" if args.every else "once",
                  "· local state", state_path(args), "· no reads or writes")
            return 0
        if args.sync:
            return scheduled(args)
        with Dashboard(("127.0.0.1", args.port), Handler) as server:
            server.args = args
            if args.reviews:
                from connected.portal import Portal
                try:
                    server.portal = Portal(args.reviews)
                except Exception:
                    parser.error('Check the private review policy and permissions.')
            server.db_path = state_path(args)
            server.host = f"127.0.0.1:{server.server_port}"
            # The legacy forecast initializes on its first read. Home needs no ledger.
            if not args.demo or args.every:
                server.refresh()
            start = ("inbox" if args.opportunities else "home") if args.demo else ""
            print(f"Open http://{server.host}/{start} • Ctrl+C to stop", flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        return 0
    except ERRORS as err:
        print(f"Dashboard unavailable: {err}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
