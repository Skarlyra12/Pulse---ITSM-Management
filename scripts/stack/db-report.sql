-- make db-report (FM-01). Fixed text: no parameter, no interpolation.
-- One read-only transaction with a statement timeout. Only SELECT statements in between.

BEGIN TRANSACTION READ ONLY;
SET LOCAL statement_timeout = '10s';

-- Every database of the cluster that is not a template: size and open connections.
SELECT d.datname AS database,
       pg_size_pretty(pg_database_size(d.oid)) AS size,
       pg_database_size(d.oid) AS bytes,
       s.numbackends AS connections
FROM pg_database AS d
JOIN pg_stat_database AS s ON s.datid = d.oid
WHERE NOT d.datistemplate
ORDER BY d.datname;

-- The development database: schema version and the two row counts. One row per item, so
-- that a script can read a value by its name.
SELECT 'schema_version' AS item, version_num AS value FROM alembic_version
UNION ALL
SELECT 'datasets', count(*)::text FROM dataset
UNION ALL
SELECT 'events', count(*)::text FROM event;

COMMIT;
