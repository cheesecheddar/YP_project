-- ПРОЕКТ миграции в PostgreSQL. На PostgreSQL не исполнялся.
-- Учётные записи, TLS, партиционирование и retention настраиваются отдельно.
CREATE TABLE server (
  id text PRIMARY KEY, name text NOT NULL, zone text NOT NULL
);
CREATE TABLE service_check (
  id text PRIMARY KEY, server_id text NOT NULL REFERENCES server(id),
  name text NOT NULL, criticality smallint NOT NULL CHECK(criticality BETWEEN 1 AND 3),
  slo numeric(6,3) NOT NULL CHECK(slo BETWEEN 0 AND 100)
);
CREATE TABLE interval (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  check_id text NOT NULL REFERENCES service_check(id),
  kind text NOT NULL CHECK(kind IN ('outages','maintenance','unknown')),
  start_at timestamptz NOT NULL, end_at timestamptz,
  CHECK(end_at IS NULL OR end_at>start_at)
);
CREATE TABLE observation (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  check_id text NOT NULL REFERENCES service_check(id),
  at timestamptz NOT NULL, status text NOT NULL CHECK(status IN ('up','down','unknown')),
  cpu_pct numeric(5,2) NOT NULL CHECK(cpu_pct BETWEEN 0 AND 100),
  memory_pct numeric(5,2) NOT NULL CHECK(memory_pct BETWEEN 0 AND 100)
);
CREATE INDEX interval_check_start ON interval(check_id,start_at);
CREATE INDEX observation_check_at ON observation(check_id,at);

-- Планирование профилактики: проект переноса, не исполненный на PostgreSQL.
CREATE TABLE maintenance_policy (
  server_id TEXT PRIMARY KEY REFERENCES server(id),
  last_service_at timestamptz NOT NULL,
  interval_days INTEGER NOT NULL CHECK(interval_days > 0),
  duration_minutes INTEGER NOT NULL CHECK(duration_minutes > 0)
);
CREATE TABLE technician (id TEXT PRIMARY KEY);
CREATE TABLE planning_window (
  id TEXT PRIMARY KEY, start_at timestamptz NOT NULL, end_at timestamptz NOT NULL
);
CREATE TABLE maintenance_task (
  id TEXT PRIMARY KEY, server_id TEXT NOT NULL REFERENCES server(id),
  due_at timestamptz NOT NULL, duration_minutes INTEGER NOT NULL CHECK(duration_minutes > 0),
  status TEXT NOT NULL CHECK(status IN ('proposed','needs_data','incident_review','no_capacity','outside_horizon')),
  rank INTEGER, window_id TEXT REFERENCES planning_window(id),
  technician_id TEXT REFERENCES technician(id), proposed_start timestamptz, proposed_end timestamptz,
  requires_approval INTEGER NOT NULL CHECK(requires_approval=1), reasons_json TEXT NOT NULL,
  CHECK(status <> 'proposed' OR (rank IS NOT NULL AND window_id IS NOT NULL AND technician_id IS NOT NULL AND proposed_start IS NOT NULL AND proposed_end IS NOT NULL))
);
