CREATE TABLE IF NOT EXISTS server (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, zone TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS service_check (
  id TEXT PRIMARY KEY, server_id TEXT NOT NULL REFERENCES server(id),
  name TEXT NOT NULL, criticality INTEGER NOT NULL CHECK(criticality BETWEEN 1 AND 3),
  slo REAL NOT NULL CHECK(slo BETWEEN 0 AND 100)
);
CREATE TABLE IF NOT EXISTS interval (
  id INTEGER PRIMARY KEY, check_id TEXT NOT NULL REFERENCES service_check(id),
  kind TEXT NOT NULL CHECK(kind IN ('outages','maintenance','unknown')),
  start_at TEXT NOT NULL, end_at TEXT
);
CREATE TABLE IF NOT EXISTS observation (
  id INTEGER PRIMARY KEY, check_id TEXT NOT NULL REFERENCES service_check(id),
  at TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('up','down','unknown')),
  cpu_pct REAL NOT NULL CHECK(cpu_pct BETWEEN 0 AND 100),
  memory_pct REAL NOT NULL CHECK(memory_pct BETWEEN 0 AND 100)
);
CREATE TABLE IF NOT EXISTS run (
  id INTEGER PRIMARY KEY CHECK(id=1), start_at TEXT NOT NULL, end_at TEXT NOT NULL,
  source_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS result (
  check_id TEXT PRIMARY KEY REFERENCES service_check(id), payload TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS interval_check_start ON interval(check_id,start_at);
CREATE INDEX IF NOT EXISTS observation_check_at ON observation(check_id,at);
CREATE TABLE IF NOT EXISTS maintenance_policy (
  server_id TEXT PRIMARY KEY REFERENCES server(id),
  last_service_at TEXT NOT NULL,
  interval_days INTEGER NOT NULL CHECK(interval_days > 0),
  duration_minutes INTEGER NOT NULL CHECK(duration_minutes > 0)
);
CREATE TABLE IF NOT EXISTS technician (id TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS planning_window (
  id TEXT PRIMARY KEY, start_at TEXT NOT NULL, end_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS maintenance_task (
  id TEXT PRIMARY KEY, server_id TEXT NOT NULL REFERENCES server(id),
  due_at TEXT NOT NULL, duration_minutes INTEGER NOT NULL CHECK(duration_minutes > 0),
  status TEXT NOT NULL CHECK(status IN ('proposed','needs_data','incident_review','no_capacity','outside_horizon')),
  rank INTEGER, window_id TEXT REFERENCES planning_window(id),
  technician_id TEXT REFERENCES technician(id), proposed_start TEXT, proposed_end TEXT,
  requires_approval INTEGER NOT NULL CHECK(requires_approval=1), reasons_json TEXT NOT NULL,
  CHECK(status <> 'proposed' OR (rank IS NOT NULL AND window_id IS NOT NULL AND technician_id IS NOT NULL AND proposed_start IS NOT NULL AND proposed_end IS NOT NULL))
);
