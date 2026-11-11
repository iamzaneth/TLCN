import json
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from unittest.mock import Mock
import pytest
from httpx import ASGITransport, AsyncClient
from live_fixtures import NOW, payload, row, wait_refresh
from app.core.config import Settings
from app.main import create_app
from app.repositories.live import LiveRepository, LiveUnavailable, connection_options
from app.services.live.geography import ProvinceValidator
from app.services.live.semantics import freshness, instant, ninjas_readings, waqi_readings


def test_waqi_iaqi_is_index_not_concentration():
    values = waqi_readings(payload(), '1583')
    pm25, pm10, o3 = values['measurements'][:3]
    assert pm25 == {'pollutant': 'pm25', 'aqi': 87}
    assert pm10['aqi'] == 0
    assert o3['aqi'] is None
    assert values['latitude'] == 21.0285 and values['longitude'] == 105.8542
    assert values['observed_at_utc'] == NOW - timedelta(hours=1)
    assert values['dominant_pollutant'] == 'pm25'
    assert waqi_readings(payload(), '1583', {'pm25': 'invalid'})['measurements'][0]['aqi'] is None
    with pytest.raises(ValueError):
        waqi_readings(payload(), '999')


def test_ninjas_unit_contract_no_conversion():
    measurements = ninjas_readings({'pm25_aqi': 87, 'pm25_concentration': 23.4, 'co_concentration': 223.64})
    assert measurements[0] == {'pollutant': 'pm25', 'aqi': 87, 'concentration_native': 23.4, 'native_unit': 'µg/m³', 'concentration_standard': 23.4, 'standard_unit': 'µg/m³'}
    assert measurements[-1]['concentration_standard'] == 223.64
    assert measurements[1]['aqi'] is None
    assert ninjas_readings({'pm25_aqi': 87, 'validation_errors': {'PM2.5': 'invalid'}})[0]['aqi'] is None


@pytest.mark.parametrize('value,expected', [('2026-11-01T14:00:00+07:00', NOW - timedelta(hours=1)), ('2026-11-01T07:00:00Z', NOW - timedelta(hours=1)), ('2026-11-01T07:00:00', None), ('bad', None), (None, None)])
def test_utc_clocks(value, expected):
    assert instant(value) == expected


def test_freshness_clocks_and_partial():
    old = NOW - timedelta(days=1)
    assert freshness('waqi', old, NOW, 'valid', NOW, 10800)['status'] == 'stale'
    assert freshness('api_ninjas', None, NOW, 'valid', NOW, 7200)['basis'] == 'collection'
    assert freshness('waqi', None, NOW, 'partial', NOW, 7200)['status'] == 'partially_valid'
    assert freshness('waqi', None, None, 'unavailable', NOW, 7200)['status'] == 'unavailable'
    assert freshness('waqi', NOW + timedelta(hours=1), NOW, 'valid', NOW, 7200)['status'] == 'invalid'


def test_live_normalization_and_map_integrity(live_service):
    station = live_service.normalize(row(), NOW)
    proxy = live_service.normalize(row('api_ninjas'), NOW)
    assert station.mapped and station.province_code == '01'
    assert station.spatial_representation == 'station'
    assert station.latitude == 21.0285  # raw provider geo, not metadata override
    assert station.measurements[0].concentration_native is None
    assert station.collection_status == 'partial' and station.validation_status == 'valid'
    assert proxy.spatial_representation == 'city_proxy'
    assert proxy.observed_at_utc is None
    assert proxy.aqi_scheme == 'api-ninjas-provider-reported-v1'
    assert proxy.measurements[0].native_unit == 'µg/m³'
    assert station.latest_snapshot_id == '2' and station.snapshot_id == '1'
    wrong = row('api_ninjas'); wrong['target']['province_code'] = '79'
    mismatch = live_service.normalize(wrong, NOW)
    assert not mismatch.mapped and mismatch.spatial_validation_status == 'mismatch'
    assert mismatch.latitude == 21.0285 and mismatch.declared_province_code == '79'
    assert mismatch.province_code is None


def test_checksum_uid_or_storage_failure_never_uses_metadata(live_service):
    live_service.repository.waqi_payload.return_value = payload('999')
    station = live_service.normalize(row(), NOW)
    assert not station.mapped and station.latitude is None and station.overall_aqi is None
    assert station.spatial_validation_status == 'unverified'
    live_service.repository.waqi_payload.side_effect = LiveUnavailable('secret internal path')
    assert live_service.normalize(row(), NOW).validation_status == 'unavailable'


def test_actual_boundaries_34_parents_and_islands():
    validator = ProvinceValidator(Settings().live_boundary_path)
    assert len(validator.shapes) == 34
    assert validator.validate(21.0285, 105.8542)['province_code'] == '01'
    assert validator.validate(200, 105)['spatial_validation_status'] == 'invalid_coordinates'
    assert validator.validate(None, 105)['spatial_validation_status'] == 'invalid_coordinates'
    assert validator.validate(0, 0)['spatial_validation_status'] == 'out_of_coverage'
    data = json.loads(Settings().live_boundary_path.read_text())
    from shapely.geometry import shape
    for feature in data['features']:
        if feature['properties'].get('regionKind') == 'archipelago':
            point = shape(feature['geometry']).representative_point()
            assert validator.validate(point.y, point.x)['province_code'] == feature['properties']['parentProvinceCode']


def test_polygon_holes_shared_boundaries_and_declared_names(tmp_path):
    polygons = [dict(type='Feature', properties={'code': '01', 'name': 'Hà Nội'}, geometry={'type': 'MultiPolygon', 'coordinates': [[[[0,0],[2,0],[2,2],[0,2],[0,0]], [[.5,.5],[.5,1],[1,1],[1,.5],[.5,.5]]]]}),
                dict(type='Feature', properties={'code': '02', 'name': 'Other'}, geometry={'type': 'Polygon', 'coordinates': [[[2,0],[3,0],[3,2],[2,2],[2,0]]]})]
    path = tmp_path/'boundary.json'; path.write_text(json.dumps({'features': polygons}))
    v = ProvinceValidator(path)
    assert v.validate(.75, .75)['spatial_validation_status'] == 'out_of_coverage'
    assert v.validate(1, 2)['spatial_validation_status'] == 'ambiguous'
    assert v.validate(.2, .2, None, 'Thành phố Hà Nội')['spatial_validation_status'] == 'valid'
    assert v.validate(.2, .2, None, 'Other')['spatial_validation_status'] == 'mismatch'


@pytest.mark.anyio
async def test_api_contract_filtering_outage_and_gold_separation(live_service):
    app = create_app(Settings())
    from app.api.auth import require_admin
    app.dependency_overrides[require_admin] = lambda: {"role": "admin", "is_active": True}
    app.state.live_service = live_service
    app.state.gold_repository.client = Mock()
    app.state.gold_repository.client.query.side_effect = AssertionError('Live must not query Gold')
    async with AsyncClient(transport=ASGITransport(app), base_url='http://test') as client:
        response = await client.get('/api/live/locations?source=waqi&province_code=01')
        assert response.status_code == 200
        assert response.headers['cache-control'] == 'private, no-cache'
        body = response.json()
        assert body['total'] == 1 and body['locations'][0]['source'] == 'waqi'
        assert not {'raw_object_path', 'payload_sha256', 'validation_errors', 'collection_run_id'} & body['locations'][0].keys()
        assert (await client.get('/api/live/locations/waqi:1583')).json()['measurements'][0]['concentration_native'] is None
        assert (await client.get('/api/live/locations/missing')).status_code == 404
        assert (await client.get('/api/live/locations?bbox=nan,0,1,2')).status_code == 422
        assert (await client.get('/api/live/locations?source=bad')).status_code == 422
        assert (await client.get('/api/live/locations?limit=1001')).status_code == 422
        assert (await client.get('/api/admin/live/summary')).status_code == 200
        live_service.repository.revision.side_effect = LiveUnavailable('password=secret', 'database_connection_failed')
        live_service.refresh()
        wait_refresh(live_service)
        response = await client.get('/api/live/locations')
        assert response.status_code == 200 and 'secret' not in response.text
        assert response.json()['cache']['waqi']['state'] == 'degraded'
        assert (await client.get('/api/live/status')).json()['available'] is True
        app.state.gold_repository.client.query.assert_not_called()


def test_connection_configuration_secrets_hidden():
    opts = connection_options('jdbc:postgresql://host:5432/postgres?user=postgres.ref&password=a%2Bb', 8)
    assert opts['password'] == 'a+b' and opts['sslmode'] == 'require'
    assert 'secret' not in repr(replace(Settings(), live_database_url='secret', live_service_key='secret'))
    with pytest.raises(LiveUnavailable):
        LiveRepository(Settings()).connect()


def test_provider_history_uses_one_clean_publication_repository():
    from app.repositories.history import HistoryRepository
    app = create_app(Settings())
    assert isinstance(app.state.gold_repository, HistoryRepository)
    assert not hasattr(app.state.gold_repository, 'channel')
    paths=app.openapi()['paths']
    assert '/api/history/series' in paths
    assert '/api/gold/provider/history' in paths
    assert '/api/gold/native/waqi/stations' in paths


def test_manifest_links_original_query_coordinates_and_does_not_accept_mismatched_records():
    repository = LiveRepository(Settings())
    snap = {'collection_run_id':'run', 'snapshot_hour_utc':'2026-11-01T07:00:00Z', 'collected_at_utc':'2026-11-01T07:01:00Z',
            'raw_object_path':'api_ninjas/raw.json','payload_sha256':'a'*64,'_manifest_object_path':'api_ninjas/manifest.json','_manifest_sha256':'b'*64}
    entry = {'location_key':'ha-noi', 'latitude':21.0285,'longitude':105.8542,'outcome':'valid','validation_status':'valid',
             'raw_object_path':snap['raw_object_path'],'payload_sha256':snap['payload_sha256'],'collected_at_utc':snap['collected_at_utc']}
    manifest = {'schema_version':1,'source':'api_ninjas','collection_run_id':'run','status':'partial','scheduled_hour_utc':snap['snapshot_hour_utc'],'expected_records':1,'records':[entry]}
    repository._storage_payload = Mock(return_value=manifest)
    assert repository.manifest_entry('api_ninjas',snap,{'location_key':'ha-noi'})['latitude'] == 21.0285
    entry['payload_sha256'] = 'c'*64
    with pytest.raises(ValueError):
        repository.manifest_entry('api_ninjas',snap,{'location_key':'ha-noi'})


def test_storage_checksum_and_path_contract(monkeypatch):
    import io
    import hashlib
    settings = replace(Settings(), live_supabase_url='https://example.supabase.co', live_service_key='server-secret')
    repository = LiveRepository(settings)
    body = json.dumps(payload()).encode()
    monkeypatch.setattr('app.repositories.live.urlopen', lambda *a, **k: io.BytesIO(body))
    snap = {'raw_object_path':'waqi/raw.json','payload_sha256':hashlib.sha256(body).hexdigest()}
    assert repository.waqi_payload(snap)['data']['idx'] == 1583
    assert repository.waqi_payload(snap)['data']['idx'] == 1583  # immutable cache
    with pytest.raises(LiveUnavailable):
        repository.waqi_payload({**snap,'payload_sha256':'0'*64})
    with pytest.raises(ValueError):
        repository.waqi_payload({**snap,'raw_object_path':'waqi/../other.json'})


def test_original_proxy_position_is_retained_if_metadata_changes(live_service):
    data = row('api_ninjas')
    data['target'].update(latitude=10.8,longitude=106.7)
    detail=live_service.normalize(data,NOW)
    assert detail.latitude == 21.0285 and detail.longitude == 105.8542
    assert detail.province_code == '01'


@pytest.mark.anyio
async def test_live_outage_does_not_disable_historical_fixture(client):
    assert (await client.get('/api/live/locations')).status_code == 503
    response = await client.get('/api/dashboard')
    assert response.status_code == 200
    assert response.json()['provinceSnapshots'][0]['provinceCode'] == 'a'


def test_settings_load_file_without_shell_export_and_process_overrides(tmp_path, monkeypatch):
    env = tmp_path/'server.env'
    env.write_text('AWS_CONNECTION_STRING=postgresql://local:5432/postgres\nAWS_SECRET_KEY="literal-$value"\nGOLD_CHANNEL=air_quality\n')
    for key in ('LIVE_DATABASE_URL','AWS_CONNECTION_STRING','LIVE_SUPABASE_SERVICE_KEY','AWS_SECRET_KEY','GOLD_CHANNEL'):
        monkeypatch.delenv(key, raising=False)
    settings=Settings.from_env(env_file=env)
    assert settings.live_database_url=='postgresql://local:5432/postgres'
    assert settings.live_service_key=='literal-$value' and settings.environment_file_loaded
    monkeypatch.setenv('AWS_SECRET_KEY','process-wins')
    assert Settings.from_env(env_file=env).live_service_key=='process-wins'
    monkeypatch.setenv('TLCN_ENV_FILE','')
    assert not Settings.from_env().environment_file_loaded


def test_storage_auth_error_has_safe_diagnostic_and_recovers(monkeypatch):
    from urllib.error import HTTPError
    import io,hashlib
    repository=LiveRepository(replace(Settings(), live_supabase_url='https://example.supabase.co',live_service_key='server-only'))
    snap={'raw_object_path':'waqi/raw.json','payload_sha256':'a'*64}
    monkeypatch.setattr('app.repositories.live.urlopen',Mock(side_effect=HTTPError('private-url',403,'private-error',{},None)))
    with pytest.raises(LiveUnavailable) as failure:
        repository.waqi_payload(snap)
    assert failure.value.code=='storage_authentication_failed'
    assert 'private' not in str(failure.value)
    body=json.dumps(payload()).encode();snap['payload_sha256']=hashlib.sha256(body).hexdigest()
    monkeypatch.setattr('app.repositories.live.urlopen',lambda *a,**k:io.BytesIO(body))
    assert repository.waqi_payload(snap)['data']['idx']==1583


def test_provider_storage_failure_does_not_suppress_other_source(live_service):
    def entry(source,snapshot,target):
        if source=='waqi':raise LiveUnavailable('no credentials','storage_authentication_failed')
        return {'latitude':21.0285,'longitude':105.8542}
    live_service.repository.manifest_entry.side_effect=entry
    locations=live_service.locations()
    assert next(l for l in locations if l.source=='waqi').verification_issue=='storage_authentication_failed'
    assert next(l for l in locations if l.source=='api_ninjas').overall_aqi==87
    summary=live_service.summary()
    assert next(p for p in summary.providers if p.source=='waqi').serving_status=='unavailable'


def test_last_verified_snapshot_survives_transient_storage_failure(live_service):
    old=live_service.locations()[0]
    assert old.overall_aqi==87
    live_service.repository.manifest_entry.side_effect=LiveUnavailable('object unavailable','storage_unavailable')
    live_service.repository.revision.return_value = 'new'
    original = live_service.repository.catalog.side_effect
    def changed(source=None):
        rows, runs, rt = original(source)
        for item in rows: item['snapshot']['snapshot_id'] = 20
        return rows, runs, rt
    live_service.repository.catalog.side_effect = changed
    live_service.refresh()
    wait_refresh(live_service)
    cached=live_service.locations()[0]
    assert cached.overall_aqi==87 and cached.snapshot_id==old.snapshot_id
    assert cached.serving_previous_verified and cached.verification_issue=='storage_unavailable'
    live_service.repository.manifest_entry.side_effect=lambda *args: {'latitude':21.0285,'longitude':105.8542}
    for entry in live_service.cache.entries.values(): entry.due = 0
    live_service.refresh()
    wait_refresh(live_service)
    assert live_service.locations()[0].verification_issue is None


def test_realtime_projection_exposes_only_minimal_expected_table():
    from app.services.live.realtime import public_change
    data={'schema':'public','table':'live_location_events','record':{'source':'waqi','location_id':'11111111-1111-1111-1111-111111111111','version':'9007199254740994','raw_payload':'secret'}}
    assert public_change({'data':data})=={'source':'waqi','location_id':'11111111-1111-1111-1111-111111111111','version':'9007199254740994'}
    assert public_change({'data':{**data,'table':'waqi_snapshots'}}) is None
    assert public_change({'data':{**data,'schema':'other'}}) is None
    assert public_change({'data':{**data,'record':{'source':'waqi','location_id':'bad','version':'1'}}}) is None


@pytest.mark.anyio
async def test_realtime_hub_fanout_and_last_subscriber_cleanup():
    import asyncio
    from app.services.live.realtime import LiveRealtimeHub
    hub=LiveRealtimeHub(Settings())
    async def pending():
        await asyncio.Event().wait()
    hub._run=pending
    first=await hub.subscribe();second=await hub.subscribe()
    task=hub.task
    first.get_nowait();second.get_nowait()
    hub._publish('change',{'version':'1'})
    assert (await first.get())==('change',{'version':'1'})
    assert (await second.get())==('change',{'version':'1'})
    await hub.unsubscribe(first);assert hub.task is task
    await hub.unsubscribe(second);assert hub.task is None and task.cancelled()


def test_live_schema_guard_prevents_arbitrary_sql_identifiers():
    with pytest.raises(ValueError): Settings(live_schema='public; DROP SCHEMA public')
    assert Settings(live_schema='tlcn_live_test_example').live_schema=='tlcn_live_test_example'


@pytest.mark.parametrize('name', ['TP. Hồ Chí Minh', 'TP Hồ Chí Minh', 'Thành phố Hồ Chí Minh', 'Hồ Chí Minh'])
def test_hcmc_alias_preserves_exact_spatial_validation(name):
    validator = ProvinceValidator(Settings().live_boundary_path)
    result = validator.validate(10.8231, 106.6297, declared_name=name)
    assert result['mapped'] and result['province_code'] == '79'
    assert not validator.validate(21.0285, 105.8542, declared_name=name)['mapped']


def test_canonical_code_outranks_name_but_never_coordinates():
    validator = ProvinceValidator(Settings().live_boundary_path)
    assert validator.validate(10.8231, 106.6297, '79', 'old city label')['mapped']
    assert not validator.validate(21.0285, 105.8542, '79', 'Hà Nội')['mapped']
    assert not validator.validate(10.8231, 106.6297, '999', 'Hồ Chí Minh')['mapped']


def test_versioned_future_query_point_does_not_reassign_original_khanh_hoa():
    config = json.loads((Path(__file__).parents[2] / 'supabase/config/proxy-query-points-v2.json').read_text())
    validator = ProvinceValidator(Settings().live_boundary_path)
    point = config['overrides'][0]
    assert not validator.validate(12.2388, 109.1967, '56')['mapped']
    future = validator.validate(point['latitude'], point['longitude'], point['province_code'])
    assert future['mapped'] and future['province_code'] == '56'
    assert point['requires_new_eligible_collection'] is True

@pytest.mark.anyio
async def test_live_etag_preserves_source_clocks_and_changes_for_new_provider_generation(live_service, monkeypatch):
    import app.api.routes.live as live_routes
    monkeypatch.setattr(live_routes, 'time', lambda: 1_800_000_000)
    app = create_app(Settings())
    app.state.live_service = live_service
    async with AsyncClient(transport=ASGITransport(app), base_url='http://test') as client:
        initial = await client.get('/api/live/locations')
        etag = initial.headers['etag']
        assert (await client.get('/api/live/locations', headers={'If-None-Match': etag})).status_code == 304
        old_station = next(r for r in initial.json()['locations'] if r['source'] == 'waqi')
        old_proxy = next(r for r in initial.json()['locations'] if r['source'] == 'api_ninjas')
        live_service.repository.revision.return_value = 'new-proxy-revision'
        def catalog(source):
            record = row(source)
            if source == 'api_ninjas':
                record['snapshot']['overall_aqi'] = 121
                record['snapshot']['snapshot_id'] = 3
                record['snapshot']['collected_at_utc'] = '2026-11-01T07:10:00Z'
            return [record], [], True
        live_service.repository.catalog.side_effect = catalog
        live_service.refresh()
        wait_refresh(live_service)
        updated = await client.get('/api/live/locations', headers={'If-None-Match': etag})
        assert updated.status_code == 200 and updated.headers['etag'] != etag
        proxy = next(r for r in updated.json()['locations'] if r['source'] == 'api_ninjas')
        station = next(r for r in updated.json()['locations'] if r['source'] == 'waqi')
        assert proxy['overall_aqi'] == 121
        assert proxy['collected_at_utc'] != old_proxy['collected_at_utc']
        assert station['overall_aqi'] == old_station['overall_aqi']
        assert station['observed_at_utc'] == old_station['observed_at_utc']


def test_missing_eligible_aqi_is_not_a_geographic_defect(live_service):
    from app.services.live.cache import CacheSnapshot
    missing_row = row('waqi')
    missing_row.update(snapshot=None, latest_validation_status='invalid')
    missing = live_service.normalize(missing_row, NOW)
    assert not missing.mapped
    assert missing.spatial_validation_status == 'not_evaluated'
    assert missing.verification_status == 'not_applicable'
    mismatch_row = row('api_ninjas')
    mismatch_row['target']['province_code'] = '79'
    mismatch = live_service.normalize(mismatch_row, NOW)
    assert mismatch.verification_status == 'verified' and not mismatch.mapped
    summary = live_service.summary(CacheSnapshot([missing, mismatch], [], [], False, {}))
    counts = {p.source: p.geographic_issues for p in summary.providers}
    assert counts == {'waqi': 0, 'api_ninjas': 1}
