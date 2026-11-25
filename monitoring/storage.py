"""Локальное хранилище демонстрационного стенда SQLite."""
import json
import sqlite3
from pathlib import Path


def save(path, data, report):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    schema = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
    with sqlite3.connect(path) as db:
        db.execute("PRAGMA foreign_keys = ON")
        db.executescript(schema)
        # Один файл БД представляет один согласованный снимок входных данных.
        for table in ("result", "observation", "interval", "service_check", "server", "run"):
            db.execute("DELETE FROM " + table)
        db.executemany("INSERT INTO server VALUES (?, ?, ?)",
                       [(s["id"], s["name"], s["zone"]) for s in data["servers"]])
        for c in data["checks"]:
            db.execute("INSERT INTO service_check VALUES (?, ?, ?, ?, ?)",
                       (c["id"], c["server_id"], c["name"], c["criticality"], c["slo"]))
            for kind in ("outages", "maintenance", "unknown"):
                db.executemany("INSERT INTO interval(check_id,kind,start_at,end_at) VALUES (?,?,?,?)",
                               [(c["id"],kind,r["start"],r.get("end")) for r in c.get(kind,[])])
            db.executemany("INSERT INTO observation(check_id,at,status,cpu_pct,memory_pct) VALUES (?,?,?,?,?)",
                           [(c["id"],r["at"],r["status"],r["cpu_pct"],r["memory_pct"]) for r in c.get("observations",[])])
        db.execute("INSERT INTO run VALUES (1, ?, ?, ?)",
                   (data["window"]["start"],data["window"]["end"],json.dumps(data,ensure_ascii=False)))
        db.executemany("INSERT INTO result(check_id,payload) VALUES (?,?)",
                       [(r["check_id"],json.dumps(r,ensure_ascii=False)) for r in report["results"]])
