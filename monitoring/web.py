"""Small read-only HTTP interface for the local load-balancing exercise."""

import argparse
import json
import os
from pathlib import Path
import re
import socket
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from .application import build_report
from .storage import save
from .__main__ import dashboard


def prepare_snapshot(input_path, results_path):
    data = json.loads(Path(input_path).read_text(encoding="utf-8"))
    report = build_report(data)
    directory = Path(results_path)
    directory.mkdir(parents=True, exist_ok=True)
    save(directory / "monitoring.sqlite3", data, report)
    (directory / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (directory / "dashboard.html").write_text(dashboard(report), encoding="utf-8")
    return report


class MonitoringHandler(BaseHTTPRequestHandler):
    server_version = "FleetMonitor/1.0"

    def do_GET(self):
        self.respond(head_only=False)

    def do_HEAD(self):
        self.respond(head_only=True)

    def respond(self, head_only):
        path = urlsplit(self.path).path
        if path == "/":
            payload = dashboard(self.server.report).encode("utf-8")
            content_type = "text/html; charset=utf-8"
            status = 200
        elif path in ("/healthz", "/api/report", "/report.json"):
            if path == "/healthz":
                data = {"status": "ok", "instance_id": self.server.instance_id}
            elif path == "/api/report":
                data = {"instance_id": self.server.instance_id, "report": self.server.report}
            else:
                data = self.server.report
            payload = json.dumps(data, ensure_ascii=False).encode("utf-8")
            content_type = "application/json; charset=utf-8"
            status = 200
        else:
            payload = b'{"error": "not found"}'
            content_type = "application/json; charset=utf-8"
            status = 404
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("X-Instance-ID", self.server.instance_id)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if not head_only:
            self.wfile.write(payload)


def main(argv=None):
    parser = argparse.ArgumentParser(description="HTTP interface for a fixed monitoring snapshot")
    parser.add_argument("--input", required=True)
    parser.add_argument("--results", default="results")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--instance", default=os.environ.get("INSTANCE_ID", socket.gethostname()))
    args = parser.parse_args(argv)
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", args.instance):
        parser.error("instance must contain 1–64 ASCII letters, digits, dots, underscores or hyphens")
    if not 1 <= args.port <= 65535:
        parser.error("port must be in the range 1–65535")
    try:
        report = prepare_snapshot(args.input, args.results)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        parser.error(str(exc))
    server = ThreadingHTTPServer((args.host, args.port), MonitoringHandler)
    server.report = report
    server.instance_id = args.instance
    print(f"instance={args.instance} listening={args.host}:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
