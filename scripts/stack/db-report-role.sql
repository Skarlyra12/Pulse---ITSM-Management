-- The role of `make db-report` (FM-01). Run once, as the cluster's owner, by
-- db-report-role.sh. Running it again brings the role back to exactly this state.
--
-- No password: the image's pg_hba.conf trusts the container's local socket and loopback,
-- and asks for a password everywhere else, which this role does not have. So it can log in
-- from inside the PostgreSQL container only.

BEGIN;

DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'pulse_report') THEN
        CREATE ROLE pulse_report;
    END IF;
END
$$;

ALTER ROLE pulse_report WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION
    NOBYPASSRLS NOINHERIT CONNECTION LIMIT 2 PASSWORD NULL;
ALTER ROLE pulse_report SET default_transaction_read_only = on;
ALTER ROLE pulse_report SET statement_timeout = '10s';

-- Start from nothing, then grant the three things the report reads. The column grants are
-- enough for count(*); the role cannot read what a dataset or an event contains.
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM pulse_report;
GRANT SELECT ON alembic_version TO pulse_report;
GRANT SELECT (id) ON dataset TO pulse_report;
GRANT SELECT (event_id) ON event TO pulse_report;

COMMIT;
