"""Shared verified-shaped snapshots; never contacts Supabase."""
from dataclasses import replace
from datetime import datetime, timezone
from unittest.mock import Mock
from app.core.config import Settings
from app.services.live.service import LiveService

NOW = datetime(2026, 11, 1, 8, tzinfo=timezone.utc)


def payload(uid='1583', geo=None):
    return {'status': 'ok', 'data': {'idx': int(uid), 'aqi': 87, 'city': {'name': 'Hanoi', 'geo': geo or [21.0285, 105.8542], 'url': 'https://aqicn.org/city/vietnam/hanoi/'}, 'time': {'iso': '2026-11-01T14:00:00+07:00'}, 'iaqi': {'pm25': {'v': 87}, 'pm10': {'v': 0}, 't': {'v': 27}}, 'dominentpol': 'pm25'}}


def row(source='waqi'):
    waqi = source == 'waqi'
    return {'source': source, 'target': {'station_id': '11111111-1111-1111-1111-111111111111', 'source_uid': '1583', 'station_name': 'Hanoi', 'location_id': '22222222-2222-2222-2222-222222222222', 'location_key': 'ha-noi', 'query_city': 'Hanoi', 'latitude': 21.0285, 'longitude': 105.8542, 'province_code': None if waqi else '01', 'province_name': None if waqi else 'Hà Nội', 'spatial_representation': 'city_proxy'},
            'snapshot': {'snapshot_id': 1, 'overall_aqi': 87, 'waqi_time': '2026-11-01T07:00:00Z', 'collected_at_utc': '2026-11-01T07:05:00Z', 'snapshot_hour_utc': '2026-11-01T07:00:00Z', 'validation_status': 'valid', 'collection_status': 'partial', 'attempt_number': 1, 'pm25_aqi': 87, 'pm25_concentration': 23.4}, 'latest_snapshot_id': '2', 'latest_collected_at_utc': NOW}


def create_live_service():
    repository = Mock()
    repository.waqi_payload.return_value = payload()
    repository.manifest_entry.side_effect = lambda source, snapshot, target: {'latitude':21.0285,'longitude':105.8542,'query_city':'Hanoi'}
    repository.revision.return_value = 'initial'
    repository.catalog.side_effect = lambda source=None: ([row(source)] if source else [row(), row('api_ninjas')], [], True)
    return LiveService(repository, replace(Settings(), live_revision_min_seconds=0))


def wait_refresh(service):
    from concurrent.futures import wait
    futures = [entry.future for entry in service.cache.entries.values() if entry.future]
    if futures:
        wait(futures, timeout=10)
