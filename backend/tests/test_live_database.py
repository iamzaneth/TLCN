"""Opt-in, destructive ONLY inside a dedicated localhost tlcn_live_test database.

LIVE_TEST_DATABASE_URL=postgresql://postgres@127.0.0.1:55439/tlcn_live_test?sslmode=disable
"""
import os
from dataclasses import replace
from pathlib import Path
from uuid import UUID
from urllib.parse import urlsplit
import psycopg
import pytest
from app.core.config import Settings
from app.repositories.live import LiveRepository

URL = os.environ.get('LIVE_TEST_DATABASE_URL')
pytestmark = pytest.mark.skipif(not URL, reason='Requires isolated LIVE_TEST_DATABASE_URL')
ROOT = Path(__file__).resolve().parents[2]
STATION = UUID('11111111-1111-1111-1111-111111111111')
LOCATION = UUID('22222222-2222-2222-2222-222222222222')
RUN = UUID('33333333-3333-3333-3333-333333333333')


@pytest.fixture(scope='module')
def database():
    parsed = urlsplit(URL)
    assert parsed.hostname in {'localhost', '127.0.0.1'} and parsed.path.startswith('/tlcn_live_test'), 'Refusing synthetic writes outside an isolated local test database'
    with psycopg.connect(URL, autocommit=True) as conn:
        conn.execute('DROP SCHEMA public CASCADE; CREATE SCHEMA public')
        conn.execute((ROOT/'supabase/tests/operational_fixture.sql').read_text())
        conn.execute((ROOT/'supabase/migrations/202611040001_live_notifications.sql').read_text())
    return URL


@pytest.fixture
def conn(database):
    with psycopg.connect(database) as c:
        c.execute('TRUNCATE public.collection_runs,public.waqi_stations,public.waqi_snapshots,public.api_ninjas_locations,public.api_ninjas_snapshots,public.live_location_events RESTART IDENTITY')
        c.execute("INSERT INTO public.waqi_stations(station_id,source_uid,station_name,is_active) VALUES (%s,'1583','Hanoi',true)", (STATION,))
        c.execute("INSERT INTO public.api_ninjas_locations(location_id,location_key,query_city,province_name,spatial_representation,is_active) VALUES (%s,'ha-noi','Hanoi','Hà Nội','city_proxy',true)", (LOCATION,))
        c.commit()
        yield c


def add_run(c, status='running', run=RUN, attempt=1, source='waqi'):
    c.execute("INSERT INTO public.collection_runs(run_id,source,scheduled_hour_utc,attempt_number,status,manifest_object_path,manifest_sha256) VALUES (%s,%s,'2026-11-01 07:00Z',%s,%s,'manifest.json',%s)", (run, source, attempt, status, 'a'*64))


def add_snapshot(c, observed='2026-11-01 07:00Z', collected='2026-11-01 07:05Z', run=RUN, validation='valid', aqi=87):
    c.execute("INSERT INTO public.waqi_snapshots(collection_run_id,station_id,snapshot_hour_utc,waqi_time,collected_at_utc,validation_status,overall_aqi) VALUES (%s,%s,'2026-11-01 07:00Z',%s,%s,%s,%s)", (run, STATION, observed, collected, validation, aqi))


def version(c, source='waqi', identifier=STATION):
    return int(c.execute('SELECT version FROM public.live_location_events WHERE source=%s AND location_id=%s', (source, identifier)).fetchone()[0])


def repo():
    return LiveRepository(replace(Settings(), live_database_url=URL))


def test_no_premature_event_and_transactional_finalization(conn):
    initial = version(conn)
    add_run(conn); add_snapshot(conn)
    assert version(conn) == initial
    conn.execute("UPDATE public.collection_runs SET status='failed' WHERE run_id=%s", (RUN,))
    assert version(conn) == initial
    conn.execute("UPDATE public.collection_runs SET status='running' WHERE run_id=%s", (RUN,))
    conn.commit()
    assert repo().catalog()[0][0]['snapshot'] is None
    conn.execute("UPDATE public.collection_runs SET status='partial' WHERE run_id=%s", (RUN,))
    assert version(conn) > initial
    with psycopg.connect(URL) as observer:
        assert version(observer) == initial  # event and source eligibility are still uncommitted
    conn.commit()
    selected = next(r for r in repo().catalog()[0] if r['source'] == 'waqi')['snapshot']
    assert selected['overall_aqi'] == 87 and selected['collection_status'] == 'partial'


def test_latest_observation_duplicate_attempts_and_out_of_order(conn):
    add_run(conn, 'succeeded'); add_snapshot(conn)
    later = UUID('44444444-4444-4444-4444-444444444444')
    add_run(conn, 'partial', later, 2)
    add_snapshot(conn, observed='2026-11-01 06:00Z', collected='2026-11-01 09:00Z', run=later, aqi=20)
    add_snapshot(conn, collected='2026-11-01 08:00Z', run=later, aqi=90)
    add_snapshot(conn, collected='2026-11-01 08:00Z', run=later, aqi=91)
    add_snapshot(conn, observed='2026-11-01 10:00Z', run=later, validation='invalid', aqi=999)
    conn.commit()
    data = next(r for r in repo().catalog()[0] if r['source'] == 'waqi')
    assert data['snapshot']['overall_aqi'] == 91
    assert str(data['latest_collected_at_utc']).startswith('2026-11-01 09:00')
    assert repo().catalog()[0] == repo().catalog()[0]  # idempotent selection
    before = version(conn)
    conn.execute("UPDATE public.collection_runs SET status='failed' WHERE run_id=%s", (later,))
    assert version(conn) > before
    conn.commit()
    assert next(r for r in repo().catalog()[0] if r['source'] == 'waqi')['snapshot']['overall_aqi'] == 87


def test_invalid_and_manifestless_runs_excluded_and_late_correction_notifies(conn):
    add_run(conn, 'succeeded'); add_snapshot(conn, validation='invalid')
    conn.commit()
    assert next(r for r in repo().catalog()[0] if r['source'] == 'waqi')['snapshot'] is None
    old = version(conn)
    conn.execute("UPDATE public.waqi_snapshots SET validation_status='partial'")
    assert version(conn) > old
    conn.execute("UPDATE public.collection_runs SET manifest_sha256=NULL")
    conn.commit()
    assert next(r for r in repo().catalog()[0] if r['source'] == 'waqi')['snapshot'] is None


def test_ninjas_finalization_and_observation_clock_absence(conn):
    add_run(conn, source='api_ninjas')
    before = version(conn, 'api_ninjas', LOCATION)
    conn.execute("INSERT INTO public.api_ninjas_snapshots(collection_run_id,location_id,snapshot_hour_utc,collected_at_utc,overall_aqi,validation_status) VALUES (%s,%s,'2026-11-01 07:00Z','2026-11-01 07:01Z',55,'valid')", (RUN, LOCATION))
    assert version(conn, 'api_ninjas', LOCATION) == before
    conn.execute("UPDATE public.collection_runs SET status='succeeded' WHERE run_id=%s", (RUN,))
    assert version(conn, 'api_ninjas', LOCATION) > before
    conn.commit()
    snapshot = next(r for r in repo().catalog()[0] if r['source'] == 'api_ninjas')['snapshot']
    assert snapshot['overall_aqi'] == 55 and 'waqi_time' not in snapshot
    assert len(repo().observations('api_ninjas', LOCATION, 24)) == 1


def test_publication_rls_and_no_raw_exposure(conn):
    assert repo().catalog()[2] is True
    conn.execute('SET LOCAL ROLE anon')
    assert len(conn.execute('SELECT * FROM public.live_location_events').fetchall()) == 2
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        conn.execute('SELECT raw_object_path FROM public.waqi_snapshots')
    conn.rollback()
    conn.execute('SET LOCAL ROLE anon')
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        conn.execute("INSERT INTO public.live_location_events VALUES ('waqi',%s,'999',now())", (STATION,))
    conn.rollback()
    conn.execute('SET LOCAL ROLE anon')
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        conn.execute('TRUNCATE public.collection_runs')
    conn.rollback()


def test_manifest_completion_is_part_of_event_eligibility(conn):
    initial = version(conn)
    add_run(conn)
    add_snapshot(conn)
    conn.execute("UPDATE public.collection_runs SET status='partial',manifest_sha256=NULL")
    assert version(conn) == initial
    conn.execute("UPDATE public.collection_runs SET manifest_sha256=%s", ('a'*64,))
    assert version(conn) > initial
    before = version(conn)
    conn.execute('UPDATE public.collection_runs SET status=status')
    assert version(conn) == before


def test_one_provider_query_failure_isolated_from_other_source(conn):
    add_run(conn,'succeeded');add_snapshot(conn);conn.commit()
    conn.execute('ALTER TABLE public.api_ninjas_snapshots RENAME TO temporary_ninjas_snapshots');conn.commit()
    try:
        targets,runs,_=repo().catalog()
        assert any(r['source']=='waqi' and r['snapshot']['overall_aqi']==87 for r in targets)
        assert next(r for r in runs if r['source']=='api_ninjas')['serving_error_code']=='database_query_failed'
    finally:
        conn.execute('ALTER TABLE public.temporary_ninjas_snapshots RENAME TO api_ninjas_snapshots');conn.commit()


def test_migration_is_idempotent_and_preserves_existing_consumer_grants(conn):
    conn.execute('GRANT SELECT ON public.latest_waqi_by_station TO anon');conn.commit()
    conn.execute((ROOT/'supabase/migrations/202611040001_live_notifications.sql').read_text());conn.commit()
    assert conn.execute("SELECT has_table_privilege('anon','public.latest_waqi_by_station','SELECT')").fetchone()[0]
    assert repo().catalog()[2] is True


def test_revision_vector_detects_a_later_commit_with_a_lower_global_sequence(conn):
    # Isolated fixture only: transactions on different identities can allocate
    # sequences in one order and commit in the opposite order.
    conn.execute("UPDATE public.live_location_events SET version='101' WHERE source='waqi'")
    other = UUID('55555555-5555-5555-5555-555555555555')
    conn.execute("INSERT INTO public.live_location_events(source,location_id,version) VALUES ('waqi',%s,'99')", (other,))
    conn.commit()
    before = repo().revision('waqi')
    conn.execute("UPDATE public.live_location_events SET version='100' WHERE location_id=%s", (other,))
    conn.commit()
    assert repo().revision('waqi') != before
    assert conn.execute("SELECT max(version::numeric) FROM public.live_location_events WHERE source='waqi'").fetchone()[0] == 101


def install_config_retry(c):
    c.execute((ROOT/'supabase/migrations/202611040002_api_ninjas_configuration_retry.sql').read_text())
    c.execute("UPDATE public.api_ninjas_locations SET updated_at_utc=now()-interval '20 minutes'")


def claim(c, source='api_ninjas'):
    return c.execute("SELECT * FROM public.claim_collection_run(%s,date_trunc('hour',now()),34)", (source,)).fetchone()


def completed_claim_fixture(c, source='api_ninjas'):
    c.execute("INSERT INTO public.collection_runs(source,scheduled_hour_utc,attempt_number,status,started_at_utc,finished_at_utc) VALUES(%s,date_trunc('hour',now()),1,'succeeded',now()-interval '10 minutes',now()-interval '5 minutes')",(source,))


def test_unchanged_catalog_retains_hourly_idempotency(conn):
    install_config_retry(conn); completed_claim_fixture(conn)
    result = claim(conn)
    assert result[2:] == (False, 'already_succeeded')
    assert conn.execute('SELECT count(*) FROM public.collection_runs').fetchone()[0] == 1


def test_changed_catalog_gets_one_new_attempt_without_changing_completed_run(conn):
    install_config_retry(conn); completed_claim_fixture(conn)
    original = conn.execute('SELECT to_jsonb(r) FROM public.collection_runs r').fetchone()[0]
    conn.execute("UPDATE public.api_ninjas_locations SET updated_at_utc=now()-interval '1 minute'")
    result = claim(conn)
    assert result[1:] == (2, True, 'created')
    assert claim(conn)[2:] == (False, 'already_running')
    conn.execute("UPDATE public.collection_runs SET status='succeeded',finished_at_utc=now() WHERE run_id=%s",(result[0],))
    assert claim(conn)[2:] == (False, 'already_succeeded')
    assert conn.execute('SELECT to_jsonb(r) FROM public.collection_runs r WHERE run_id=%s',(original['run_id'],)).fetchone()[0] == original


def test_query_catalog_edit_does_not_change_waqi_claims(conn):
    install_config_retry(conn); completed_claim_fixture(conn, 'waqi')
    conn.execute("UPDATE public.api_ninjas_locations SET updated_at_utc=now()")
    assert claim(conn, 'waqi')[2:] == (False, 'already_succeeded')


def test_config_retry_preserves_input_validation(conn):
    install_config_retry(conn)
    for query in ["SELECT * FROM public.claim_collection_run('bad',date_trunc('hour',now()),34)",
                  "SELECT * FROM public.claim_collection_run('api_ninjas',date_trunc('hour',now())+interval '1 hour',34)",
                  "SELECT * FROM public.claim_collection_run('api_ninjas',now(),0)"]:
        with pytest.raises(psycopg.Error), conn.transaction():
            conn.execute(query)


def test_config_retry_rpc_is_not_executable_by_public_clients(conn):
    install_config_retry(conn)
    for role in ('anon','authenticated'):
        assert conn.execute("SELECT has_function_privilege(%s,'public.claim_collection_run(text,timestamp with time zone,integer)','EXECUTE')",(role,)).fetchone()[0] is False


def test_concurrent_configuration_retries_claim_only_one_new_run(conn):
    from concurrent.futures import ThreadPoolExecutor
    install_config_retry(conn); completed_claim_fixture(conn)
    conn.execute("UPDATE public.api_ninjas_locations SET updated_at_utc=now()-interval '1 minute'")
    conn.commit()
    def request():
        with psycopg.connect(URL) as other:
            return claim(other)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(lambda _:request(),range(2)))
    assert sum(result[2] for result in results)==1
    assert sorted(result[3] for result in results)==['already_running','created']
    assert conn.execute('SELECT count(*) FROM public.collection_runs').fetchone()[0]==2
