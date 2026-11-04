"""Cache tests use public serving models; no production writes or Storage reads."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Event
from time import monotonic
from unittest.mock import Mock
import json

from app.core.config import Settings
from app.repositories.live import LiveUnavailable
from app.services.live.service import LiveService
from live_fixtures import payload, row, wait_refresh


def service(path=None):
    repo = Mock()
    repo.revision.return_value = 'v1'
    repo.catalog.side_effect = lambda source=None: ([row(source)], [], True)
    repo.manifest_entry.return_value = {'latitude':21.0285, 'longitude':105.8542}
    repo.waqi_payload.return_value = payload()
    return LiveService(repo, replace(Settings(), live_revision_min_seconds=0, live_cache_path=path))


def test_cold_warm_index_and_unchanged_revision_skip_verification():
    live = service()
    assert len(live.locations()) == 2
    assert live.detail('waqi:1583').overall_aqi == 87
    initial = live.repository.manifest_entry.call_count
    for _ in range(10):
        assert len(live.locations(province_code='01')) == 2
    assert live.repository.catalog.call_count == 2
    live.refresh(); wait_refresh(live)
    assert live.repository.catalog.call_count == 2
    assert live.repository.manifest_entry.call_count == initial
    assert live.cache.diagnostics()['waqi']['state'] == 'ready'
    live.cache.close()


def test_concurrent_cold_single_flight_per_source():
    live = service()
    entered, release = Event(), Event()
    original = live.repository.catalog.side_effect
    def blocked(source=None):
        entered.set(); release.wait(5)
        return original(source)
    live.repository.catalog.side_effect = blocked
    with ThreadPoolExecutor(max_workers=12) as pool:
        futures = [pool.submit(live.locations) for _ in range(12)]
        assert entered.wait(2)
        release.set()
        assert all(len(f.result(5)) == 2 for f in futures)
    assert live.repository.catalog.call_count == 2
    live.cache.close()


def test_swr_event_mid_refresh_and_newest_generation_wins():
    live = service(); live.locations()
    entered, release = Event(), Event()
    original = live.repository.catalog.side_effect
    def blocked(source=None):
        entered.set(); release.wait(5)
        records, runs, rt = original(source)
        records[0]['snapshot']['overall_aqi'] = 92
        records[0]['snapshot']['snapshot_id'] = 2
        return records, runs, rt
    live.repository.revision.return_value = 'v2'
    live.repository.catalog.side_effect = blocked
    live.cache.notice(dict(source='api_ninjas', version='2'))
    assert entered.wait(2)
    start = monotonic()
    assert live.detail('api_ninjas:ha-noi').overall_aqi == 87
    assert monotonic() - start < .1
    # A newer event arriving during the first refresh cannot be forgotten.
    live.cache.notice(dict(source='api_ninjas', version='3'))
    release.set(); wait_refresh(live); wait_refresh(live)
    assert live.detail('api_ninjas:ha-noi').overall_aqi == 92
    assert live.cache.entries['api_ninjas'].applied == 2
    assert live.cache.entries['waqi'].loads == 1
    live.cache.close()


def test_cloud_failure_retains_source_and_backoff_then_recovers():
    live = service(); before = live.locations()
    live.repository.revision.side_effect = LiveUnavailable(code='database_connection_failed')
    live.refresh(); wait_refresh(live)
    assert [d.version for d in live.locations()] == [d.version for d in before]
    count = live.repository.revision.call_count
    for _ in range(10): live.refresh()
    assert live.repository.revision.call_count == count
    assert live.cache.diagnostics()['waqi']['state'] == 'degraded'
    live.repository.revision.side_effect = None
    for entry in live.cache.entries.values(): entry.due = 0
    live.refresh(); wait_refresh(live)
    assert live.cache.diagnostics()['waqi']['state'] == 'ready'
    live.cache.close()


def test_one_provider_outage_does_not_remove_other_generation():
    live = service(); live.locations()
    live.repository.revision.side_effect = lambda source: (_ for _ in ()).throw(LiveUnavailable(code='database_query_failed')) if source == 'waqi' else 'v1'
    live.refresh(); wait_refresh(live)
    assert len(live.locations()) == 2
    info = live.cache.diagnostics()
    assert info['waqi']['state'] == 'degraded' and info['api_ninjas']['state'] == 'ready'
    live.cache.close()


def test_persistence_restart_integrity_and_boundary_identity(tmp_path):
    path = tmp_path/'public-snapshot.json'
    live = service(path); live.locations(); wait_refresh(live); live.cache.close()
    assert path.stat().st_mode & 0o777 == 0o600
    text = path.read_text()
    assert all(private not in text for private in ('raw_object_path','payload_sha256','collection_run_id','password'))
    restarted = service(path)
    # Prove restored serving does not wait for cloud verification.
    restarted.repository.revision.side_effect = LiveUnavailable(code='database_connection_failed')
    assert len(restarted.locations()) == 2
    wait_refresh(restarted)
    assert restarted.cache.diagnostics()['waqi']['persisted']
    restarted.cache.close()
    from app.services.live.cache import fingerprint
    data = json.loads(text); data['payload']['schema'] = 999
    data['sha256'] = fingerprint(data['payload'])
    path.write_text(json.dumps(data))
    corrupt = service(path)
    assert not corrupt.cache.entries['waqi'].loaded
    assert len(corrupt.locations()) == 2
    corrupt.cache.close()
    path.write_text('{broken-json')
    malformed = service(path)
    assert not malformed.cache.entries['waqi'].loaded
    malformed.cache.close()
    path.write_text(text)
    changed_boundary = tmp_path/'boundary.geojson'
    changed_boundary.write_text(Settings().live_boundary_path.read_text() + '\n')
    different = LiveService(Mock(), replace(Settings(), live_cache_path=path, live_boundary_path=changed_boundary))
    assert not different.cache.entries['waqi'].loaded
    different.cache.close()


def test_same_metadata_reuses_projection_and_changed_coordinates_revalidate():
    live = service(); live.locations()
    count = live.repository.manifest_entry.call_count
    live.repository.revision.return_value = 'v2'
    live.refresh(); wait_refresh(live)
    assert live.repository.manifest_entry.call_count == count
    original = live.repository.catalog.side_effect
    def changed(source=None):
        rows, runs, rt = original(source)
        rows[0]['target']['province_code'] = '79'
        return rows, runs, rt
    live.repository.catalog.side_effect = changed
    live.repository.revision.return_value = 'v3'
    live.refresh(); wait_refresh(live)
    assert not live.detail('api_ninjas:ha-noi').mapped
    assert live.repository.manifest_entry.call_count > count
    live.cache.close()


def test_deferred_public_hint_is_not_lost_inside_rate_limit():
    live = service()
    live.settings = replace(live.settings, live_revision_min_seconds=1)
    live.cache.settings = live.settings
    live.locations()
    live.refresh()
    assert live.cache.diagnostics()['waqi']['revalidation_pending']
    from time import sleep
    sleep(1.01)
    live.locations(); wait_refresh(live)
    assert live.cache.entries['waqi'].checks == 2
    assert not live.cache.diagnostics()['waqi']['revalidation_pending']
    live.cache.close()


def test_out_of_order_commits_for_different_locations_are_not_dropped():
    live = service(); live.locations()
    live.cache.notice(dict(source='api_ninjas', location_id='a', version='101'))
    wait_refresh(live)
    live.cache.notice(dict(source='api_ninjas', location_id='b', version='100'))
    wait_refresh(live)
    assert live.cache.entries['api_ninjas'].applied == 2
    loads = live.cache.entries['api_ninjas'].loads
    live.cache.notice(dict(source='api_ninjas', location_id='a', version='99'))
    wait_refresh(live)
    assert live.cache.entries['api_ninjas'].loads == loads
    live.cache.close()


def test_missing_event_table_does_not_allow_anonymous_hints_to_force_catalog_scans():
    live = service()
    live.repository.revision.return_value = None
    live.locations()
    for _ in range(3):
        live.refresh(); wait_refresh(live)
    assert live.repository.catalog.call_count == 2
    live.cache.close()


def test_response_generation_and_rows_are_captured_atomically():
    live = service(); snapshot = live.snapshot()
    old_generation = snapshot.cache['api_ninjas']['generation']
    original = live.repository.catalog.side_effect
    def changed(source=None):
        rows, runs, rt = original(source)
        rows[0]['snapshot']['overall_aqi'] = 99
        rows[0]['snapshot']['snapshot_id'] = 99
        return rows, runs, rt
    live.repository.catalog.side_effect = changed
    live.repository.revision.return_value = 'v2'
    live.refresh(); wait_refresh(live)
    assert next(d for d in snapshot[0] if d.source == 'api_ninjas').overall_aqi == 87
    assert snapshot.cache['api_ninjas']['generation'] == old_generation
    assert live.snapshot().cache['api_ninjas']['generation'] != old_generation
    assert live.summary(snapshot).cache['api_ninjas']['generation'] == old_generation
    live.cache.close()
