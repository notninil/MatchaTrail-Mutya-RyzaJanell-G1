\set ON_ERROR_STOP on
-- Run only in a verified target. Set expected_database in the private psql session.
SELECT current_database() = :'expected_database' AS target_matches \gset
\if :target_matches
\else
\echo Refusing to apply Owner cafe grants to an unexpected database.
\quit
\endif

BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '15s';

DO $verify$
BEGIN
    IF NOT EXISTS (
        SELECT FROM public.django_migrations
        WHERE app = 'checkins' AND name = '0004_owner_cafe_catalog'
    ) THEN
        RAISE EXCEPTION 'Apply the approved Django migration before the runtime grants';
    END IF;
    IF NOT EXISTS (
        SELECT FROM pg_roles
        WHERE rolname = 'matchatrail_runtime' AND rolcanlogin
          AND NOT (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls)
    ) THEN
        RAISE EXCEPTION 'Unexpected runtime role';
    END IF;
    IF pg_get_serial_sequence('public.checkins_cafe', 'id')
       IS DISTINCT FROM 'public.checkins_cafe_id_seq'
       OR pg_get_serial_sequence('public.checkins_cafehour', 'id')
       IS DISTINCT FROM 'public.checkins_cafehour_id_seq' THEN
        RAISE EXCEPTION 'Unexpected sequence ownership';
    END IF;
    IF NOT has_table_privilege('matchatrail_runtime', 'public.checkins_cafe', 'SELECT')
       OR NOT has_table_privilege('matchatrail_runtime', 'public.checkins_menuitem', 'SELECT')
       OR NOT has_table_privilege('matchatrail_runtime', 'public.checkins_menuitem', 'INSERT')
       OR has_column_privilege('matchatrail_runtime', 'public.checkins_menuitem', 'display_name', 'UPDATE')
       OR has_column_privilege('matchatrail_runtime', 'public.checkins_menuitem', 'identity_key', 'UPDATE')
       OR has_column_privilege('matchatrail_runtime', 'public.checkins_cafe', 'owner_id', 'UPDATE')
       OR has_table_privilege('matchatrail_runtime', 'public.checkins_cafe', 'DELETE, TRUNCATE')
       OR has_table_privilege('matchatrail_runtime', 'public.checkins_menuitem', 'DELETE, TRUNCATE') THEN
        RAISE EXCEPTION 'Unexpected existing runtime privileges';
    END IF;
    IF EXISTS (
        SELECT FROM pg_roles
        WHERE rolname IN ('anon', 'authenticated', 'service_role')
          AND (
            has_any_column_privilege(oid, 'public.checkins_cafehour', 'SELECT, INSERT, UPDATE, REFERENCES')
            OR has_table_privilege(oid, 'public.checkins_cafehour', 'DELETE, TRUNCATE, TRIGGER')
            OR has_sequence_privilege(oid, 'public.checkins_cafehour_id_seq', 'SELECT, USAGE, UPDATE')
          )
    ) THEN
        RAISE EXCEPTION 'Unexpected Supabase API role access to the new schedule objects';
    END IF;
END
$verify$;

GRANT INSERT ON public.checkins_cafe TO matchatrail_runtime;
GRANT UPDATE (name, description, address, city, price_range,
              public_phone, public_email, is_active, is_archived)
    ON public.checkins_cafe TO matchatrail_runtime;
GRANT SELECT, INSERT ON public.checkins_cafehour TO matchatrail_runtime;
GRANT UPDATE (opens_at, closes_at) ON public.checkins_cafehour TO matchatrail_runtime;
GRANT UPDATE (description, price, status) ON public.checkins_menuitem TO matchatrail_runtime;
GRANT USAGE ON SEQUENCE public.checkins_cafe_id_seq, public.checkins_cafehour_id_seq
    TO matchatrail_runtime;

COMMIT;
