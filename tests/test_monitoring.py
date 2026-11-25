import copy
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from monitoring.core import analyze
from monitoring.__main__ import dashboard, main
from monitoring.storage import save


class MonitoringTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(Path("data/demo.json").read_text(encoding="utf-8"))

    def result(self):
        return {r["check_id"]:r for r in analyze(self.data)["results"]}["api"]

    def test_reference_calculation(self):
        r=self.result()
        self.assertEqual(r["raw_downtime_minutes"],150)
        self.assertEqual(r["downtime_minutes"],90)
        self.assertEqual(r["effective_minutes"],43140)
        self.assertAlmostEqual(r["availability_pct"],99.7913769123783)
        self.assertAlmostEqual(r["budget_minutes"],43.14)
        self.assertAlmostEqual(r["excess_minutes"],46.86)

    def test_no_outages(self):
        self.data["checks"][0]["outages"]=[]
        self.assertEqual(self.result()["availability_pct"],100)

    def test_duplicate_and_overlapping_outages(self):
        self.data["checks"][0]["outages"]*=3
        self.assertEqual(self.result()["downtime_minutes"],90)

    def test_duplicate_maintenance(self):
        self.data["checks"][0]["maintenance"]*=2
        self.assertEqual(self.result()["maintenance_minutes"],60)

    def test_clip_both_boundaries(self):
        self.data["checks"][0]["maintenance"]=[]
        self.data["checks"][0]["outages"]=[
            {"start":"2026-08-31T23:00:00Z","end":"2026-09-01T00:15:00Z"},
            {"start":"2026-09-30T23:45:00Z","end":"2026-10-01T01:00:00Z"}]
        self.assertEqual(self.result()["downtime_minutes"],30)

    def test_open_interval(self):
        self.data["checks"][0]["maintenance"]=[]
        self.data["checks"][0]["outages"]=[{"start":"2026-09-30T23:30:00Z","end":None}]
        self.assertEqual(self.result()["downtime_minutes"],30)

    def test_unknown_is_not_uptime(self):
        r={r["check_id"]:r for r in analyze(self.data)["results"]}["backup"]
        self.assertIsNone(r["availability_pct"])
        self.assertAlmostEqual(r["availability_lower_pct"],99.5833333333)
        self.assertEqual(r["availability_upper_pct"],100)

    def test_unknown_down_overlap(self):
        c=self.data["checks"][0]
        c["unknown"]=copy.deepcopy(c["outages"])
        self.assertEqual(self.result()["unknown_minutes"],0)

    def test_full_maintenance(self):
        self.data["checks"][0]["maintenance"]=[self.data["window"]]
        self.assertIsNone(self.result()["availability_pct"])
        self.assertEqual(self.result()["priority"],"N/A")

    def test_timezone_equivalence(self):
        self.data["checks"][0]["outages"][0]["start"]="2026-09-05T13:00:00+03:00"
        self.assertEqual(self.result()["downtime_minutes"],90)

    def test_priority_critical_down(self):
        self.data["checks"][0]["observations"][0]["status"]="down"
        self.assertEqual(self.result()["priority"],"P1")

    def test_stale_measurement(self):
        self.data["checks"][0]["observations"][0]["at"]="2026-09-30T20:00:00Z"
        self.assertEqual(self.result()["state"],"unknown")

    def test_invalid_inputs(self):
        mutations=[
            lambda d:d["window"].update(end=d["window"]["start"]),
            lambda d:d["window"].update(start="2026-09-01T00:00:00"),
            lambda d:d["checks"][0].update(slo=101),
            lambda d:d["checks"][0].update(server_id="missing"),
            lambda d:d["checks"][0]["outages"][0].update(end="2026-09-05T09:00:00Z"),
            lambda d:d["checks"][0]["observations"][0].update(cpu_pct=float("nan")),
            lambda d:d["checks"][0]["observations"][0].update(status="broken"),
            lambda d:d["checks"].append(copy.deepcopy(d["checks"][0])),
        ]
        for mutate in mutations:
            with self.subTest(mutation=mutate):
                data=copy.deepcopy(self.data);mutate(data)
                with self.assertRaises(ValueError):analyze(data)

    def test_storage_idempotent_and_fk(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"demo.db"
            for _ in range(2):save(path,self.data,analyze(self.data))
            with sqlite3.connect(path) as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM result").fetchone()[0],3)
                self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(),[])
                self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0],"ok")

    def test_dashboard_escaping(self):
        self.data["checks"][0]["name"]="<script>alert(1)</script>"
        page=dashboard(analyze(self.data))
        self.assertNotIn("<script>",page)
        self.assertIn("&lt;script&gt;",page)

    def test_cli_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            args=["--input","data/demo.json","--output",tmp+"/r.json","--html",tmp+"/r.html","--db",tmp+"/r.db"]
            self.assertEqual(main(args),0)
            self.assertEqual(len(json.loads(Path(tmp+"/r.json").read_text())["results"]),3)


if __name__=="__main__":unittest.main(verbosity=2)
