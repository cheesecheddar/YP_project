"""Exercise actual HTTP parsing and responses without requiring a listening port."""

import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from monitoring.application import build_report
from monitoring.web import MonitoringHandler, prepare_snapshot


ROOT = Path(__file__).resolve().parents[1]


class Connection:
    def __init__(self, request):
        self.input = io.BytesIO(request)
        self.output = io.BytesIO()

    def makefile(self, *args, **kwargs):
        return self.input

    def sendall(self, data):
        self.output.write(data)


class QuietHandler(MonitoringHandler):
    def log_message(self, *args):
        pass


class WebTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = build_report(json.loads((ROOT / "data/demo.json").read_text()))

    def request(self, path, method="GET", instance="api1"):
        connection = Connection(f"{method} {path} HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n".encode())
        server = SimpleNamespace(report=self.report, instance_id=instance)
        QuietHandler(connection, ("127.0.0.1", 12345), server)
        head, body = connection.output.getvalue().split(b"\r\n\r\n", 1)
        lines = head.decode().split("\r\n")
        headers = dict(line.split(": ", 1) for line in lines[1:])
        return int(lines[0].split()[1]), headers, body

    def test_api_preserves_calculation_and_identifies_replica(self):
        status, headers, body = self.request("/api/report", instance="api2")
        self.assertEqual(status, 200)
        payload = json.loads(body)
        self.assertEqual(payload["instance_id"], "api2")
        self.assertEqual(headers["X-Instance-ID"], "api2")
        self.assertEqual(payload["report"], self.report)

    def test_dashboard_contains_real_results(self):
        status, headers, body = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", headers["Content-Type"])
        self.assertIn("99.79138", body.decode())
        self.assertIn("Состояние парка серверов", body.decode())
        self.assertIn("План профилактического обслуживания узлов", body.decode())
        self.assertIn("62.5", body.decode())

    def test_health_is_json_and_not_cached(self):
        status, headers, body = self.request("/healthz?probe=1")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), {"status": "ok", "instance_id": "api1"})
        self.assertEqual(headers["Cache-Control"], "no-store")

    def test_head_has_correct_length_without_body(self):
        status, headers, body = self.request("/api/report", method="HEAD")
        self.assertEqual(status, 200)
        self.assertEqual(body, b"")
        self.assertGreater(int(headers["Content-Length"]), 0)

    def test_other_paths_do_not_expose_files(self):
        status, _, body = self.request("/../../data/demo.json")
        self.assertEqual(status, 404)
        self.assertEqual(json.loads(body)["error"], "not found")

    def test_startup_saves_a_snapshot_in_an_isolated_directory(self):
        with TemporaryDirectory() as directory:
            report = prepare_snapshot(ROOT / "data/demo.json", directory)
            self.assertEqual(report, self.report)
            self.assertEqual(json.loads((Path(directory) / "report.json").read_text()), self.report)
            self.assertTrue((Path(directory) / "monitoring.sqlite3").is_file())
            self.assertTrue((Path(directory) / "dashboard.html").is_file())


if __name__ == "__main__":
    unittest.main()
