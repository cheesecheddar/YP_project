-- Выполненные индивидуальные упражнения SQLite, не практикум БФТ.
PRAGMA foreign_keys = ON;
SELECT s.id AS server, c.name AS service, c.slo
FROM server AS s JOIN service_check AS c ON c.server_id=s.id
ORDER BY s.id;
SELECT kind, COUNT(*) AS records FROM interval GROUP BY kind ORDER BY kind;
BEGIN;
UPDATE service_check SET slo=99.95 WHERE id='database';
SELECT id,slo FROM service_check WHERE id='database';
ROLLBACK;
SELECT id,slo FROM service_check WHERE id='database';
PRAGMA integrity_check;
