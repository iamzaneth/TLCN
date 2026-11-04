-- Additive operational notification infrastructure. Existing snapshots/views stay intact.
-- Apply as database owner after reviewing the audit and taking the normal schema backup.
BEGIN;
CREATE SEQUENCE IF NOT EXISTS public.live_location_event_version;
CREATE TABLE IF NOT EXISTS public.live_location_events (
    source text NOT NULL CHECK (source IN ('waqi', 'api_ninjas')),
    location_id uuid NOT NULL,
    version text NOT NULL,
    changed_at_utc timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (source, location_id)
);
ALTER TABLE public.live_location_events ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.live_location_events FROM PUBLIC, anon, authenticated;
GRANT USAGE ON SCHEMA public TO anon, authenticated;
GRANT SELECT ON public.live_location_events TO anon, authenticated;
DO $$ BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname='service_role') THEN
        GRANT USAGE ON SCHEMA public TO service_role;
        GRANT SELECT ON public.live_location_events TO service_role;
    END IF;
END $$;
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname='public' AND tablename='live_location_events' AND policyname='live_notification_read') THEN
        CREATE POLICY live_notification_read ON public.live_location_events FOR SELECT TO anon, authenticated USING (true);
    END IF;
END $$;
REVOKE ALL ON SEQUENCE public.live_location_event_version FROM PUBLIC, anon, authenticated;

-- Preserve existing operational table/view grants: external consumers cannot be
-- identified exhaustively from current connections. Only the new event table
-- is hardened here; broader grant changes require a separate audited change.

CREATE OR REPLACE FUNCTION public.touch_live_location(p_source text, p_location uuid) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
BEGIN
    -- Conflict row locks serialize each entity's version allocation across transactions.
    INSERT INTO public.live_location_events(source, location_id, version)
    VALUES (p_source, p_location, nextval('public.live_location_event_version')::text)
    ON CONFLICT (source, location_id) DO UPDATE
      SET version = nextval('public.live_location_event_version')::text,
          changed_at_utc = clock_timestamp();
END;
$$;
REVOKE ALL ON FUNCTION public.touch_live_location(text, uuid) FROM PUBLIC, anon, authenticated;

CREATE OR REPLACE FUNCTION public.live_snapshot_changed() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
DECLARE item jsonb; provider text; identity_column text; state text;
BEGIN
    provider := CASE WHEN TG_TABLE_NAME='waqi_snapshots' THEN 'waqi' ELSE 'api_ninjas' END;
    identity_column := CASE WHEN provider='waqi' THEN 'station_id' ELSE 'location_id' END;
    -- Include both sides of a correction/move/deletion so revoked records disappear.
    FOR item IN SELECT value FROM jsonb_array_elements(
        CASE WHEN TG_OP='INSERT' THEN jsonb_build_array(to_jsonb(NEW))
             WHEN TG_OP='DELETE' THEN jsonb_build_array(to_jsonb(OLD))
             ELSE jsonb_build_array(to_jsonb(OLD),to_jsonb(NEW)) END)
    LOOP
        SELECT status INTO state FROM public.collection_runs WHERE run_id=(item->>'collection_run_id')::uuid AND source=provider
            AND manifest_object_path IS NOT NULL AND manifest_sha256 ~ '^[a-fA-F0-9]{64}$';
        -- No event for running/failed runs. Finalization handles snapshots inserted earlier.
        -- Invalidations in eligible runs also notify, so stale public records are removed.
        IF state IN ('succeeded','partial') THEN
            PERFORM public.touch_live_location(provider, (item->>identity_column)::uuid);
        END IF;
    END LOOP;
    RETURN NULL;
END;
$$;
REVOKE ALL ON FUNCTION public.live_snapshot_changed() FROM PUBLIC, anon, authenticated;
CREATE OR REPLACE TRIGGER live_waqi_snapshot AFTER INSERT OR UPDATE OR DELETE ON public.waqi_snapshots
    FOR EACH ROW EXECUTE FUNCTION public.live_snapshot_changed();
CREATE OR REPLACE TRIGGER live_ninjas_snapshot AFTER INSERT OR UPDATE OR DELETE ON public.api_ninjas_snapshots
    FOR EACH ROW EXECUTE FUNCTION public.live_snapshot_changed();

CREATE OR REPLACE FUNCTION public.live_run_finalized() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
DECLARE location uuid; new_eligible boolean; old_eligible boolean := false;
BEGIN
    -- After every materially changed final state, including eligibility revocation.
    -- No event for running -> failed or repeated unchanged finalization.
    new_eligible := NEW.status IN ('succeeded','partial') AND NEW.manifest_object_path IS NOT NULL
        AND COALESCE(NEW.manifest_sha256 ~ '^[a-fA-F0-9]{64}$',false);
    IF TG_OP='UPDATE' THEN
        IF NEW IS NOT DISTINCT FROM OLD THEN RETURN NULL; END IF;
        old_eligible := OLD.status IN ('succeeded','partial') AND OLD.manifest_object_path IS NOT NULL
            AND COALESCE(OLD.manifest_sha256 ~ '^[a-fA-F0-9]{64}$',false);
    END IF;
    IF NOT new_eligible AND NOT old_eligible THEN RETURN NULL; END IF;
    FOR location IN SELECT DISTINCT station_id FROM public.waqi_snapshots WHERE collection_run_id=NEW.run_id ORDER BY station_id LOOP
        PERFORM public.touch_live_location('waqi', location);
    END LOOP;
    FOR location IN SELECT DISTINCT location_id FROM public.api_ninjas_snapshots WHERE collection_run_id=NEW.run_id ORDER BY location_id LOOP
        PERFORM public.touch_live_location('api_ninjas', location);
    END LOOP;
    RETURN NULL;
END;
$$;
REVOKE ALL ON FUNCTION public.live_run_finalized() FROM PUBLIC, anon, authenticated;
CREATE OR REPLACE TRIGGER live_collection_finalization AFTER INSERT OR UPDATE ON public.collection_runs
    FOR EACH ROW EXECUTE FUNCTION public.live_run_finalized();

CREATE OR REPLACE FUNCTION public.live_target_changed() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
DECLARE provider text; identity_column text; item jsonb;
BEGIN
    provider := CASE WHEN TG_TABLE_NAME='waqi_stations' THEN 'waqi' ELSE 'api_ninjas' END;
    identity_column := CASE WHEN provider='waqi' THEN 'station_id' ELSE 'location_id' END;
    item := CASE WHEN TG_OP='DELETE' THEN to_jsonb(OLD) ELSE to_jsonb(NEW) END;
    PERFORM public.touch_live_location(provider, (item->>identity_column)::uuid);
    RETURN NULL;
END;
$$;
REVOKE ALL ON FUNCTION public.live_target_changed() FROM PUBLIC, anon, authenticated;
CREATE OR REPLACE TRIGGER live_waqi_target AFTER INSERT OR UPDATE OR DELETE ON public.waqi_stations
    FOR EACH ROW EXECUTE FUNCTION public.live_target_changed();
CREATE OR REPLACE TRIGGER live_ninjas_target AFTER INSERT OR UPDATE OR DELETE ON public.api_ninjas_locations
    FOR EACH ROW EXECUTE FUNCTION public.live_target_changed();

CREATE INDEX IF NOT EXISTS live_waqi_observation_order ON public.waqi_snapshots
    (station_id, waqi_time DESC NULLS LAST, collected_at_utc DESC, snapshot_id DESC)
    WHERE validation_status IN ('valid','partial');
CREATE INDEX IF NOT EXISTS live_ninjas_snapshot_order ON public.api_ninjas_snapshots
    (location_id, snapshot_hour_utc DESC, collected_at_utc DESC, snapshot_id DESC)
    WHERE validation_status IN ('valid','partial');
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_publication WHERE pubname='supabase_realtime') THEN
        CREATE PUBLICATION supabase_realtime;
    END IF;
END $$;
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_publication_tables WHERE pubname='supabase_realtime' AND schemaname='public' AND tablename='live_location_events') THEN
        ALTER PUBLICATION supabase_realtime ADD TABLE public.live_location_events;
    END IF;
END $$;
-- Subscribers listen to INSERT/UPDATE on this table only, never to latest_* views.
NOTIFY pgrst, 'reload schema';
COMMIT;
