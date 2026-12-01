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
        for table in ("maintenance_task", "maintenance_policy", "technician", "planning_window",
                      "result", "observation", "interval", "service_check", "server", "run"):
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
        if "planning" in data:
            config = data["planning"]
            db.executemany("INSERT INTO maintenance_policy VALUES (?,?,?,?)",
                           [(p['server_id'],p['last_service_at'],p['interval_days'],p['duration_minutes']) for p in config['policies']])
            db.executemany("INSERT INTO technician VALUES (?)",[(t,) for t in config['technicians']])
            db.executemany("INSERT INTO planning_window VALUES (?,?,?)",
                           [(w['id'],w['start'],w['end']) for w in config['windows']])
        for task in report.get('maintenance_plan',{}).get('tasks',[]):
            db.execute("INSERT INTO maintenance_task VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                       (task['id'],task['server_id'],task['due_at'],task['duration_minutes'],task['status'],task['rank'],
                        task['window_id'],task['technician_id'],task['proposed_start'],task['proposed_end'],1,
                        json.dumps(task['reasons'],ensure_ascii=False)))
