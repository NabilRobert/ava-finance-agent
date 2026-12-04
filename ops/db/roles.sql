-- Ava's database roles, one per job. Run once per cluster with a login that
-- may create roles. Idempotent. No password is set here, so none is ever in
-- the repo: a deploy sets each one from a secret file. Pattern copied from the
-- finance tracker (whatsapp-finance-tracker, ops/db/roles.sql at 254365c).
--
--   ava_owner     owns the tables and runs migrations; the running app never uses it.
--   ava_app       the running Ava: reads and writes its own tables.
--   ava_pipeline  the observability pipeline: SELECT on the metadata tables only (N4).
DO $$
DECLARE
    role_name text;
BEGIN
    FOREACH role_name IN ARRAY ARRAY['ava_owner', 'ava_app', 'ava_pipeline'] LOOP
        IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = role_name) THEN
            EXECUTE format('CREATE ROLE %I LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS', role_name);
        END IF;
    END LOOP;
END
$$;
