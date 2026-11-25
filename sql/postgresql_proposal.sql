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
