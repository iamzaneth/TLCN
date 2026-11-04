-- Retry a completed API Ninjas hour only when its query catalog has changed.
-- Existing runs, snapshots, manifests and normal hourly idempotency are retained.
-- Same signature/owner/ACL/security boundary as the audited cloud function.
CREATE OR REPLACE FUNCTION public.claim_collection_run(
    p_source text, p_scheduled_hour_utc timestamp with time zone, p_expected_records integer
)
RETURNS TABLE(claimed_run_id uuid, claimed_attempt smallint, claimed boolean, reason text)
LANGUAGE plpgsql SECURITY DEFINER SET search_path TO ''
AS $function$
DECLARE
    v_latest public.collection_runs%rowtype;
    v_success_started timestamp with time zone;
    v_config_changed boolean := false;
    v_next integer;
    v_id uuid;
BEGIN
    IF p_source NOT IN ('waqi', 'api_ninjas') THEN
        RAISE EXCEPTION 'Invalid source';
    END IF;
    IF p_scheduled_hour_utc IS NULL
       OR p_scheduled_hour_utc <> date_trunc('hour', p_scheduled_hour_utc)
       OR p_scheduled_hour_utc > now()
       OR p_scheduled_hour_utc < now() - interval '7 days' THEN
        RAISE EXCEPTION 'Invalid scheduled hour';
    END IF;
    IF p_expected_records IS NULL OR p_expected_records <= 0 THEN
        RAISE EXCEPTION 'Invalid expected records';
    END IF;
    PERFORM pg_catalog.pg_advisory_xact_lock(
        pg_catalog.hashtext(p_source), pg_catalog.hashtext(p_scheduled_hour_utc::text));
    SELECT * INTO v_latest FROM public.collection_runs
      WHERE source=p_source AND scheduled_hour_utc=p_scheduled_hour_utc
      ORDER BY attempt_number DESC LIMIT 1 FOR UPDATE;
    IF FOUND THEN
        SELECT max(started_at_utc) INTO v_success_started FROM public.collection_runs
          WHERE source=p_source AND scheduled_hour_utc=p_scheduled_hour_utc AND status='succeeded';
        IF v_success_started IS NOT NULL THEN
            IF p_source='api_ninjas' THEN
                -- Use start, not finish: a configuration edit DURING a run must
                -- also receive a new attempt. Catalog updates must advance updated_at_utc.
                SELECT EXISTS (SELECT 1 FROM public.api_ninjas_locations
                  WHERE updated_at_utc > v_success_started) INTO v_config_changed;
            END IF;
            IF NOT v_config_changed THEN
                RETURN QUERY SELECT v_latest.run_id, v_latest.attempt_number::smallint, false, 'already_succeeded'::text;
                RETURN;
            END IF;
        END IF;
        IF v_latest.status='running' THEN
            RETURN QUERY SELECT v_latest.run_id, v_latest.attempt_number::smallint, false, 'already_running'::text;
            RETURN;
        END IF;
    END IF;
    v_next := coalesce(v_latest.attempt_number,0)+1;
    IF v_next > 32767 THEN
        RAISE EXCEPTION 'Attempt limit exceeded';
    END IF;
    INSERT INTO public.collection_runs(source,scheduled_hour_utc,attempt_number,expected_records,status)
      VALUES(p_source,p_scheduled_hour_utc,v_next,p_expected_records,'running') RETURNING run_id INTO v_id;
    RETURN QUERY SELECT v_id,v_next::smallint,true,'created'::text;
END;
$function$;
-- Preserve existing service-role grants and never expose this write RPC publicly.
REVOKE ALL ON FUNCTION public.claim_collection_run(text,timestamp with time zone,integer) FROM PUBLIC,anon,authenticated;
