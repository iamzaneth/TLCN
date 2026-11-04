import logging
from datetime import datetime, timezone
from hashlib import sha256
from threading import Lock
from app.repositories.live import LiveUnavailable
from app.schemas.live import LiveDetail, LiveLocation, LiveSummary, ProviderCoverage
from app.services.live.geography import ProvinceValidator
from app.services.live.cache import CacheSnapshot
from app.services.live.semantics import freshness, instant, ninjas_readings, number, waqi_readings, UNIT_CONTRACT


class LiveService:
    def __init__(self, repository, settings):
        self.repository, self.settings = repository, settings
        self._geography = None
        self._geography_lock = Lock()
        from app.services.live.cache import ValidatedCache
        self.cache = ValidatedCache(repository, settings, self.normalize)

    @property
    def geography(self):
        with self._geography_lock:
            if self._geography is None:
                try:
                    self._geography = ProvinceValidator(self.settings.live_boundary_path)
                except (OSError, ValueError, KeyError) as exc:
                    raise LiveUnavailable(code='boundary_unavailable') from exc
        return self._geography

    def normalize(self, row, now):
        source, target, snapshot = row['source'], row['target'], row.get('snapshot') or {}
        waqi = source == 'waqi'
        source_key = str(target['source_uid'] if waqi else target['location_key'])
        validation = snapshot.get('validation_status') or ('invalid' if row.get('latest_validation_status') == 'invalid' else 'unavailable')
        observed = instant(snapshot.get('waqi_time')) if waqi else None
        values = dict(latitude=target.get('latitude') if not waqi else None, longitude=target.get('longitude') if not waqi else None,
                      display_name=target.get('station_name') if waqi else target.get('query_city') or target['location_key'],
                      overall_aqi=number(snapshot.get('overall_aqi')), dominant_pollutant=None, measurements=[], weather={},
                      source_url=None, attribution=[dict(name='WAQI' if waqi else 'API Ninjas')])
        verified = True
        verification_issue = None
        verification_status = 'verified' if snapshot else 'not_applicable'
        entry = {}
        if snapshot:
            try:
                entry = self.repository.manifest_entry(source, snapshot, target)
                if not waqi:
                    values.update(latitude=entry.get('latitude'), longitude=entry.get('longitude'), display_name=entry.get('query_city') or values['display_name'])
            except (LiveUnavailable, ValueError, KeyError, TypeError) as exc:
                verified = False
                verification_issue = exc.code if isinstance(exc, LiveUnavailable) else 'integrity_failed'
                verification_status = 'invalid' if verification_issue == 'integrity_failed' else 'unavailable'
                validation = 'invalid' if verification_status == 'invalid' else 'unavailable'
                logging.getLogger(__name__).warning('Live verification failed: source=%s code=%s', source, verification_issue)
                values.update(latitude=None, longitude=None, overall_aqi=None)
        if waqi and snapshot and verified:
            try:
                values.update(waqi_readings(self.repository.waqi_payload(snapshot), source_key, snapshot.get('validation_errors')))
                # Both independent persisted clocks must agree; a differing raw snapshot is unusable.
                if values['observed_at_utc'] != observed:
                    raise ValueError('Observation timestamp mismatch')
            except (LiveUnavailable, ValueError, KeyError, TypeError) as exc:
                verified = False
                verification_issue = exc.code if isinstance(exc, LiveUnavailable) else 'integrity_failed'
                verification_status = 'invalid' if verification_issue == 'integrity_failed' else 'unavailable'
                validation = 'invalid' if verification_status == 'invalid' else 'unavailable'
                logging.getLogger(__name__).warning('Live verification failed: source=%s code=%s', source, verification_issue)
                values.update(latitude=None, longitude=None, overall_aqi=None, measurements=[], weather={})
        elif not waqi and verified:
            values['measurements'] = ninjas_readings(snapshot)
        if snapshot and values['overall_aqi'] is None and validation == 'valid':
            validation = 'partial'
        if not waqi and target.get('spatial_representation') != 'city_proxy':
            validation = 'invalid'
        # Malformed coordinates are diagnostic records, never Pydantic/coercion failures.
        import math
        for axis in ('latitude', 'longitude'):
            coordinate = values[axis]
            if isinstance(coordinate, bool) or not isinstance(coordinate, (int, float)) or not math.isfinite(coordinate):
                values[axis] = None
        declared_name = entry.get('province_name') or target.get('province_name')
        geo = self.geography.validate(values['latitude'], values['longitude'], target.get('province_code'), declared_name)
        if not verified:
            geo.update(spatial_validation_status='unverified', mapped=False)
        elif not snapshot:
            # No eligible observation means geography has not been assessed.
            # Missing AQI must not be reported as a coordinate defect.
            geo.update(spatial_validation_status='not_evaluated', mapped=False)
        collected = instant(snapshot.get('collected_at_utc'))
        threshold = self.settings.live_waqi_fresh_seconds if waqi else self.settings.live_ninjas_fresh_seconds
        # Missing actual WAQI clock is explicit; never synthesize it from the collection hour.
        values.pop('observed_at_utc', None)
        detail = dict(id=source + ':' + source_key, source=source, source_key=source_key,
            **values, **geo, verification_status=verification_status, verification_issue=verification_issue, declared_province_code=target.get('province_code'), declared_province_name=declared_name,
            spatial_representation='station' if waqi else 'city_proxy', aqi_scheme=source.replace('_', '-') + '-provider-reported-v1',
            applicability_profile='station_reference' if waqi else 'proxy_estimate', observed_at_utc=observed,
            scheduled_at_utc=instant(snapshot.get('snapshot_hour_utc')), collected_at_utc=collected,
            latest_collected_at_utc=instant(row.get('latest_collected_at_utc')), latest_snapshot_id=row.get('latest_snapshot_id'),
            snapshot_id=str(snapshot['snapshot_id']) if snapshot else None, attempt_number=snapshot.get('attempt_number'),
            collection_status=snapshot.get('collection_status'), validation_status=validation,
            freshness=freshness(source, observed, collected, validation, now, threshold),
            version=sha256(repr((snapshot, target, row.get('latest_snapshot_id'))).encode()).hexdigest(),
            measurement_semantics='Provider AQI; WAQI IAQI values are indices, not concentrations.' if waqi else 'City proxy; provider AQI and concentrations. Actual observation time is unavailable.',
            unit_contract_url=None if waqi else UNIT_CONTRACT)
        return LiveDetail(**detail)

    def refresh(self):
        # Public requests can request a bounded revision check, never force a scan.
        for source in ('waqi', 'api_ninjas'):
            self.cache.schedule(source, hint=True)

    def snapshot(self, **filters):
        snapshot = self.cache.snapshot(**filters)
        details, rows, runs, realtime = snapshot
        now = datetime.now(timezone.utc)
        current = [d.model_copy(update={'freshness': type(d.freshness)(**freshness(d.source, d.observed_at_utc, d.collected_at_utc,
                    d.validation_status, now, d.freshness.threshold_seconds))}) for d in details]
        return CacheSnapshot(current, rows, runs, realtime, snapshot.cache)

    def locations(self, source=None, province_code=None, bbox=None, freshness_status=None, spatial_representation=None, snapshot=None):
        details, *_ = snapshot if snapshot is not None else self.snapshot(source=source, province_code=province_code, spatial_representation=spatial_representation)
        rows = [LiveLocation(**d.model_dump()) for d in details
                if (not source or d.source == source) and (not province_code or d.province_code == province_code and d.mapped)
                and (not freshness_status or d.freshness.status == freshness_status)
                and (not spatial_representation or d.spatial_representation == spatial_representation)]
        if bbox:
            west, south, east, north = bbox
            rows = [r for r in rows if r.mapped and r.latitude is not None and r.longitude is not None
                    and west <= r.longitude <= east and south <= r.latitude <= north]
        return rows

    def detail(self, identifier):
        detail = self.cache.lookup(identifier)
        if detail is None:
            return None
        return detail.model_copy(update={'freshness': type(detail.freshness)(**freshness(detail.source, detail.observed_at_utc,
            detail.collected_at_utc, detail.validation_status, datetime.now(timezone.utc), detail.freshness.threshold_seconds))})

    def observations(self, identifier, limit):
        details, rows, *_ = self.snapshot()
        for detail, row in zip(details, rows):
            if detail.id == identifier:
                if row is None:  # A sanitized persisted generation has no private operational rows.
                    rows, _, _ = self.repository.catalog(source=detail.source)
                    row = next((r for r in rows if str(r['target'].get('source_uid') if detail.source == 'waqi' else r['target'].get('location_key')) == detail.source_key), None)
                    if row is None:
                        return None
                target_id = row['target']['station_id' if row['source'] == 'waqi' else 'location_id']
                snapshots = self.repository.observations(row['source'], target_id, limit)
                # This is an operational snapshot history, not a published Gold series or interpolated hourly mean.
                return [self.normalize({**row, 'snapshot': snapshot}, datetime.now(timezone.utc)) for snapshot in snapshots]
        return None

    def summary(self, snapshot=None):
        snapshot = snapshot if snapshot is not None else self.snapshot()
        details, _, runs, _ = snapshot
        coverage = []
        for source in ('waqi', 'api_ninjas'):
            group = [d for d in details if d.source == source]
            run = next((r for r in runs if r['source'] == source), {})
            errors = sorted({d.verification_issue for d in group if d.verification_issue} | ({run['serving_error_code']} if run.get('serving_error_code') else set()))
            available = sum(d.overall_aqi is not None and d.validation_status != 'invalid' for d in group)
            serving_status = 'unavailable' if run.get('serving_error_code') or (group and available == 0) else 'partial' if errors or available < len(group) or run.get('status') in ('failed','partial','running') else 'available'
            coverage.append(ProviderCoverage(source=source, configured=None if run.get('serving_error_code') else len(group),
                serving_status=serving_status, verification_issues=errors,
                scheduler_status=run.get('scheduler_status', 'unknown'), scheduler_checked_at_utc=run.get('scheduler_checked_at_utc'),
                available=sum(d.overall_aqi is not None and d.validation_status != 'invalid' for d in group),
                **{s: sum(d.freshness.status == s for d in group) for s in ('fresh', 'stale', 'unavailable', 'partially_valid', 'invalid')},
                geographic_issues=sum(d.verification_status == 'verified' and not d.mapped for d in group),
                latest_successful_collection_utc=run.get('latest_successful_collection_utc'), latest_run_status=run.get('status'),
                expected_records=run.get('expected_records'), successful_records=run.get('successful_records'), failed_records=run.get('failed_records')))
        return LiveSummary(cache=snapshot.cache, generated_at_utc=datetime.now(timezone.utc), providers=coverage, diagnostics=[LiveLocation(**d.model_dump()) for d in details if not d.mapped])
