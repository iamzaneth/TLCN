-- OPTIONAL REPAIR, not automatically applied with the Live migration.
-- Audit found active Cron jobs calling net.http_post while pg_net is absent.
-- Enabling the extension can resume production requests at the NEXT Cron tick.
-- Review collector deployment/authentication/quota before an operator applies this.
-- Reference: https://supabase.com/docs/guides/database/extensions/pg_net
BEGIN;
CREATE SCHEMA IF NOT EXISTS extensions;
CREATE EXTENSION IF NOT EXISTS pg_net WITH SCHEMA extensions;
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
                   WHERE n.nspname='net' AND p.proname='http_post') THEN
        RAISE EXCEPTION 'pg_net installed without expected net.http_post; inspect platform extension version';
    END IF;
END $$;
COMMIT;
-- This script deliberately does not invoke Edge Functions or change Cron jobs.
