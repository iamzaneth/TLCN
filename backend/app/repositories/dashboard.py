"""Existing dashboard presentation backed directly by AQ Lakehouse products."""
from datetime import date,datetime,timedelta,timezone,time
from itertools import groupby
from collections.abc import Iterator
from app.repositories.history import HistoryRepository,VN
from app.schemas.dashboard import DashboardData,ProvinceSnapshot,DashboardTrendRecord,DashboardMetadata,MetricMetadata
from app.schemas.exceedances import ModelDailySamples, ModelPollutant
from app.services.exceedances.engine import Observation
from app.services.exceedances.registry import RegulatoryPollutant
from app.services.temporal import DashboardQuery
from app.repositories.base import DataSourceUnavailable
from pydantic.alias_generators import to_camel
from dataclasses import replace
from app.core.result_cache import ResultCache


def metric_names():
    names = {}
    for name, field in DashboardTrendRecord.model_fields.items():
        if name in ('province_code', 'date', 'metric_sample_counts', 'metric_quality_reasons'):
            continue
        names[name] = name
        wire = field.serialization_alias or field.alias
        if wire:
            names[wire] = name
    return names


DASHBOARD_METRICS = metric_names()
DASHBOARD_DIMENSIONS = ('dim_series', 'dim_source', 'dim_aqi_method', 'dim_location')

class DashboardRepository:
    def __init__(self,client):
        self.history=HistoryRepository(client)
        self.cache=ResultCache(max_entries=16,max_bytes=64_000_000)
        self.payloads=ResultCache(max_entries=16,max_bytes=64_000_000)
        self.catalogs=ResultCache(max_entries=8,max_bytes=1_000_000)

    def get_expert_catalog(self):
        h=self.history;c=h.resolve()
        def load():
            locations=h.client.query("SELECT l.province_id code,l.name,min(f.period_start) start,max(f.period_end) end_exclusive FROM "+h.pinned(c,'aqi_period')+' f JOIN '+h.pinned(c,'series')+' s ON f.series_id=s.series_id JOIN '+h.pinned(c,'location')+" l ON l.location_id=s.location_id WHERE s.source_system='cams' AND s.location_grain='province' AND f.period_grain='monthly' GROUP BY l.province_id,l.name ORDER BY l.province_id")
            if not locations:raise DataSourceUnavailable('No published CAMS catalog')
            rows=h.client.query("SELECT metric_code,canonical_unit FROM "+h.pinned(c,'dim_metric')+" WHERE unit_verification_status='verified_source_contract' AND metric_category IN ('pollutant','environmental')")
            pretty={'ug/m3':'µg/m³','mg/m2':'mg/m²','degC':'°C'}
            metrics={}
            from app.repositories.gold.colors import concentration_metadata
            colors=concentration_metadata('monthly_sample_weighted_mean')
            for row in rows:
                key=row['metric_code'];unit=row['canonical_unit']
                if key not in DashboardTrendRecord.model_fields or not unit or unit=='unknown':continue
                field=DashboardTrendRecord.model_fields[key];wire=field.serialization_alias or field.alias or to_camel(key)
                metrics[wire]=colors[wire] if wire in colors and pretty.get(unit,unit)=='µg/m³' else MetricMetadata(unit=pretty.get(unit,unit),quantity=key)
            metrics['aqi']=MetricMetadata(unit='AQI',quantity='index',display_name='AQI trung bình',display_resolution='monthly',conversion_method='mean(valid daily AQI); annual sum_daily_aqi / valid_days')
            return dict(source='cams',cadences=['monthly'],timeline=c['publication_id'],
                start=min(str(row['start']) for row in locations),
                end=(date.fromisoformat(max(str(row['end_exclusive']) for row in locations))-timedelta(days=1)).isoformat(),
                locations=[dict(code=row['code'],name=row['name']) for row in locations],
                metrics={key:value.model_dump(by_alias=True) for key,value in metrics.items()})
        return self.catalogs.get(c['publication_id'],load)

    def _selection(self,query):
        query=query or DashboardQuery();h=self.history;c=h.resolve(query.timeline_id)
        if any(name not in DASHBOARD_METRICS for name in query.metrics):
            raise ValueError('Unknown dashboard metric')
        query=replace(query,timeline_id=c['publication_id'],source=query.source or 'cams',
                      province_codes=tuple(sorted(set(query.province_codes))),
                      metrics=tuple(sorted({DASHBOARD_METRICS[name] for name in query.metrics})))
        return query,c

    def get_dashboard(self,query=None):
        query,c=self._selection(query)
        return self.cache.get(query,lambda:self._build_dashboard(query,c))

    def get_model_daily_samples(self, start: date, end: date, pollutant: ModelPollutant,
                                timeline_id: str, province_code: str | None = None) -> list[ModelDailySamples]:
        from app.repositories.sql import literal, timestamp

        history = self.history
        context = history.resolve(timeline_id)
        fact = history.pinned(context, 'fact_pollutant_measurement')
        series = history.pinned(context, 'series')
        locations = history.pinned(context, 'location')
        first = timestamp(datetime.combine(start, time(), VN))
        after_last = timestamp(datetime.combine(end + timedelta(days=1), time(), VN))
        province_filter = f'AND l.province_id = {literal(province_code)}' if province_code else ''
        rows = history.client.query(f"""
            SELECT l.province_id, max(l.name) AS province_name,
                   CAST(f.period_start_utc AT TIME ZONE 'Asia/Ho_Chi_Minh' AS DATE) AS local_day,
                   array_agg(f.value) FILTER (
                       WHERE f.quality_status = 'ok' AND f.valid_samples > 0 AND is_finite(f.value) AND f.value >= 0
                   ) AS samples
            FROM {fact} f
            JOIN {series} s ON s.series_id = f.series_id
            JOIN {locations} l ON l.location_id = s.location_id
            WHERE s.source_system = 'cams' AND s.location_grain = 'province' AND l.province_id IS NOT NULL
              AND f.granularity = 'hourly' AND f.metric = {literal(pollutant)}
              AND f.temporal_support = 'instantaneous_model_value'
              AND f.unit_verification_status = 'verified_source_contract' AND f.unit IN ('ug/m3', 'µg/m³')
              AND f.period_start_utc >= {first} AND f.period_start_utc < {after_last}
              {province_filter}
            GROUP BY 1, 3
            HAVING count(DISTINCT f.series_id) = 1 AND count(*) = count(DISTINCT f.period_start_utc)
        """)
        return [
            ModelDailySamples(row['province_id'], row['province_name'], date.fromisoformat(row['local_day']),
                              tuple(row['samples'] or ()))
            for row in rows
        ]

    def get_regulatory_scope(self, timeline_id: str | None = None):
        history = self.history
        context = history.resolve(timeline_id)
        locations = history.pinned(context, 'location')
        # Use province names for both station and modeled series mapped to a province.
        return context['publication_id'], history.client.query(f"""
            SELECT province_id AS code, min(name) AS name
            FROM {locations}
            WHERE location_grain = 'province' AND province_id IS NOT NULL
            GROUP BY province_id ORDER BY name, code
        """)

    def get_regulatory_observations(self, start: datetime, end: datetime, pollutant: RegulatoryPollutant,
                                    timeline_id: str, province_code: str | None) -> list[Observation]:
        from app.repositories.sql import literal, timestamp

        history = self.history
        context = history.resolve(timeline_id)
        fact = history.pinned(context, 'fact_pollutant_measurement')
        series = history.pinned(context, 'series')
        locations = history.pinned(context, 'location')
        province_filter = f'AND l.province_id = {literal(province_code)}' if province_code else ''
        rows = history.client.query(f"""
            SELECT f.series_id, l.name, l.province_id, s.source_system,
                   f.period_start_utc, f.period_end_utc,
                   CASE WHEN is_finite(f.value) AND f.value >= 0 THEN f.value END AS value,
                   f.quality_status IN ('ok', 'valid', 'complete') AND f.valid_samples > 0 AS valid
            FROM {fact} f
            JOIN {series} s ON s.series_id = f.series_id
            JOIN {locations} l ON l.location_id = s.location_id
            WHERE f.granularity = 'hourly' AND f.metric = {literal(pollutant)}
              AND f.temporal_support = 'validated_1h_mean'
              AND f.unit_verification_status = 'verified_source_contract'
              AND f.unit IN ('ug/Nm3', 'µg/Nm³')
              AND json_extract_scalar(f.lineage_json, '$.reference_basis') = 'qcvn_standard'
              AND json_extract_scalar(f.lineage_json, '$.measurement_type') = 'measured'
              AND s.source_system NOT IN ('waqi', 'cams')
              AND f.period_start_utc >= {timestamp(start)} AND f.period_start_utc < {timestamp(end)}
              {province_filter}
        """)
        return [
            Observation(
                location_id=row['series_id'], location_name=row['name'], province_code=row['province_id'],
                source=row['source_system'], pollutant=pollutant, start=row['period_start_utc'],
                end=row['period_end_utc'], value=row['value'], unit='µg/Nm³', basis='qcvn_standard',
                valid=row['valid'], averaging_basis='validated_1h_mean', measurement_type='measured',
                publication_id=context['publication_id'], published=True, provenance=row['series_id'],
            )
            for row in rows
        ]

    def get_cams_regulatory_series(self, start: datetime, end: datetime, pollutant: RegulatoryPollutant,
                                  timeline_id: str, province_code: str | None) -> Iterator[list[Observation]]:
        from app.repositories.sql import literal, timestamp

        history = self.history
        context = history.resolve(timeline_id)
        fact = history.pinned(context, 'fact_pollutant_measurement')
        series = history.pinned(context, 'series')
        locations = history.pinned(context, 'location')
        province_filter = f'AND l.province_id = {literal(province_code)}' if province_code else ''
        # Pack hourly records by series/day to stay within Trino's response row limit.
        rows = history.client.query(f"""
            SELECT f.series_id, l.name, l.province_id,
                   CAST(f.period_start_utc AT TIME ZONE 'Asia/Ho_Chi_Minh' AS DATE) AS local_day,
                   array_agg(ROW(to_unixtime(f.period_start_utc), to_unixtime(f.period_end_utc),
                                 CASE WHEN is_finite(f.value) AND f.value >= 0 THEN f.value END,
                                 f.quality_status = 'ok' AND f.valid_samples > 0)) AS hours
            FROM {fact} f
            JOIN {series} s ON s.series_id = f.series_id
            JOIN {locations} l ON l.location_id = s.location_id
            WHERE f.granularity = 'hourly' AND f.metric = {literal(pollutant)}
              AND f.temporal_support = 'instantaneous_model_value'
              AND f.unit_verification_status = 'verified_source_contract' AND f.unit IN ('ug/m3', 'µg/m³')
              AND s.source_system = 'cams' AND s.location_grain = 'province' AND l.province_id IS NOT NULL
              AND f.period_start_utc >= {timestamp(start)} AND f.period_start_utc < {timestamp(end)}
              {province_filter}
            GROUP BY 1, 2, 3, 4
            ORDER BY f.series_id, local_day
        """)
        for series_id, days in groupby(rows, key=lambda row: row['series_id']):
            yield [
                Observation(
                    location_id=series_id, location_name=row['name'], province_code=row['province_id'],
                    source='cams', pollutant=pollutant, start=datetime.fromtimestamp(start_s, timezone.utc),
                    end=datetime.fromtimestamp(end_s, timezone.utc), value=value, unit='µg/m³',
                    basis='cams_assumed_standard', valid=valid, averaging_basis='assumed_cams_hourly',
                    measurement_type='modeled', publication_id=context['publication_id'],
                    published=True, provenance=series_id,
                )
                for row in days for start_s, end_s, value, valid in row['hours']
            ]

    def get_dashboard_payload(self,query=None,admin=False):
        query,c=self._selection(query)
        def render():
            # Serialization and the admin projection only read this DTO. Other
            # consumers retain copy isolation; avoid cloning thousands of models
            # just to encode them into an immutable cached response.
            data = None
            if query.snapshot_only:
                full = self.cache.peek(replace(query, snapshot_only=False))
                if full is not None:
                    data = full.model_copy(update={'dashboard_trend_records': []})
            if data is None:
                data=self.cache.get(query,lambda:self._build_dashboard(query,c),copy_result=False)
            if admin:
                from app.services.admin_projection import project_admin_dashboard
                data=project_admin_dashboard(data)
            return data.model_dump_json(by_alias=True,exclude_unset=True).encode()
        return self.payloads.get((admin,query),render,copy_result=False)

    def _bounds(self, c, query, product, grain, at, conditions):
        h = self.history
        materialized = c.get('dashboard_bounds')
        if materialized:
            physical = {'aqi_hourly': 'fact_aqi_hourly', 'aqi_daily': 'fact_aqi_daily',
                        'aqi_period': 'fact_aqi_period'}[product]
            pins = c['snapshots']
            entry = materialized.get(product, {})
            dimensions = {name: pins['nessie.aq_gold.' + name] for name in DASHBOARD_DIMENSIONS}
            if entry.get('snapshots') == [pins['nessie.aq_gold.' + physical], *dimensions.values()]:
                selected = [
                    series_id for series_id, (source, method, profile, province) in materialized['series'].items()
                    if source == query.source and (not query.series_id or query.series_id == series_id)
                    and (not query.method_version or query.method_version == method)
                    and (not query.applicability_profile or query.applicability_profile == profile)
                    and (not query.province_codes or province in query.province_codes)
                ]
                by_series = entry['rows'][grain]
                rows = [by_series[series_id] for series_id in selected if series_id in by_series]
                if not rows:
                    return {'lo': None, 'hi': None}
                hi = max(row['hi'] for row in rows)
                return {'lo': min(row['lo'] for row in rows), 'hi': max(row['hi'] for row in rows),
                        'period_end': max((row['period_end'] for row in rows if 'period_end' in row), default=None),
                        'shared_latest_slot': len(rows) == len(selected) and all(row['hi'] == hi for row in rows)}
        # Older publications remain readable during deployment and rollback.
        period_end = ',max(f.period_end) period_end' if product == 'aqi_period' else ''
        rows = h.client.query(
            f'SELECT min(f.{at}) lo,max(f.{at}) hi{period_end} FROM {h.pinned(c, product)} f '
            f"JOIN {h.pinned(c, 'series')} s ON f.series_id=s.series_id WHERE " + ' AND '.join(conditions))
        return rows[0] if rows else {'lo': None, 'hi': None}

    def _build_dashboard(self,query,c):
        h=self.history
        grain='hourly' if query.resolution in ('3h','hourly') else query.resolution
        source=query.source or 'cams'
        conditions=['s.source_system='+self.literal(source),"s.location_grain='province'"]
        if query.series_id:conditions.append('s.series_id='+self.literal(query.series_id))
        if query.method_version:conditions.append('s.method_version='+self.literal(query.method_version))
        if query.applicability_profile:conditions.append('s.applicability_profile='+self.literal(query.applicability_profile))
        if query.province_codes:conditions.append('s.location_id IN (SELECT location_id FROM '+h.pinned(c,'location')+' WHERE province_id IN ('+','.join(self.literal(code) for code in query.province_codes)+'))')
        if query.compatibility_id and query.compatibility_id not in (source,query.series_id):raise ValueError('Selected compatibility does not match source/series')
        if grain=='hourly':product='aqi_hourly';at='hour_start_utc'
        elif grain=='daily':product='aqi_daily';at='local_date'
        else:product='aqi_period';at='period_start';conditions.append('f.period_grain='+self.literal(grain))
        bounds=self._bounds(c,query,product,grain,at,conditions)
        if bounds['hi'] is None:
            return DashboardData(province_snapshots=[],dashboard_trend_records=[],emission_records=[],emission_sectors=[])
        def instant(value):
            text=str(value).replace('Z','+00:00');at=datetime.fromisoformat(text)
            return at.replace(tzinfo=VN if len(text)==10 else timezone.utc) if at.tzinfo is None else at
        latest_instant=instant(bounds['hi']);latest=latest_instant.astimezone(VN).date().isoformat()
        if grain=='hourly':
            lo,hi=query.bounds(latest_instant.isoformat());hi+=timedelta(microseconds=1)
            start,end=lo.isoformat(),hi.isoformat()
        else:
            start=instant(query.start).astimezone(VN).date().isoformat() if query.start else (date.fromisoformat(latest)-timedelta(days=365)).isoformat()
            end=(instant(query.end).astimezone(VN).date()+timedelta(days=1)).isoformat() if query.end else (date.fromisoformat(latest)+timedelta(days=1)).isoformat()
        # If every matching CAMS series has an AQI row at the default latest
        # hour, no earlier timestamp can contribute to its snapshot. Rows with
        # a null AQI still count as present and keep their published quality.
        one_snapshot_slot = (query.snapshot_only and source == 'cams' and query.resolution == 'hourly'
                             and not query.start and not query.end and bounds.get('shared_latest_slot'))
        scan_start = latest_instant.isoformat() if one_snapshot_slot else start
        result=h.history('aqi',grain,scan_start,end,'province',source_system=source,series_id=query.series_id,
            method_version=query.method_version,publication_id=c['publication_id'],limit=25000,applicability_profile=query.applicability_profile,context=c,province_ids=query.province_codes,dashboard_projection=True,latest_only=query.snapshot_only and not one_snapshot_slot,three_hourly=query.resolution=='3h')
        if result['next_cursor']:raise DataSourceUnavailable('Dashboard scope exceeds bounded result; narrow filters')
        points={};names={};identities={};unmapped=set();multiple_points={};point_catalog={}
        for row in result['rows']:
            code=row['province_id'];when=row['period_start'];key=(code,when)
            if code is None:unmapped.add(row['series_id']);continue
            if source=='api_ninjas':point_catalog[row['series_id']]={k:row.get(k) for k in ('series_id','location_id','province_id','latitude','longitude','name','spatial_representation')}
            if key in points:
                if source!='api_ninjas':raise DataSourceUnavailable('Choose one source/method series per province')
                multiple_points.setdefault(key,set()).update([identities[code].get('series_id'),row['series_id']])
                points[key].update(aqi=None,metric_sample_counts=None,metric_quality_reasons={'aqi':'multiple_provider_sampling_points_select_series'})
                identities[code]=dict(row,series_id=None,location_id=None,quality_status='ambiguous_sampling_points',coverage_ratio=None)
                continue
            names[code]=row['name'];points[key]=dict(province_code=code,date=when,aqi=row['value'],pm25=None,pm10=None,o3=None,no2=None,so2=None,co=None,metric_sample_counts={'aqi':row.get('valid_days',1)})
            identities[code]=row
        filters=["f.granularity="+self.literal(grain),'s.source_system='+self.literal(source),"s.location_grain='province'"]
        if grain=='hourly':
            scan_lo = latest_instant if one_snapshot_slot else lo
            filters += ['f.period_start_utc>=TIMESTAMP '+self.literal(scan_lo.astimezone(timezone.utc).strftime('%Y-%m-%d %H:%M:%S.%f')+' UTC'),'f.period_start_utc<TIMESTAMP '+self.literal(hi.astimezone(timezone.utc).strftime('%Y-%m-%d %H:%M:%S.%f')+' UTC')]
        else:
            filters += ['f.period_start_utc>=TIMESTAMP '+self.literal(start+' 00:00:00 Asia/Ho_Chi_Minh'),'f.period_start_utc<TIMESTAMP '+self.literal(end+' 00:00:00 Asia/Ho_Chi_Minh')]
        if query.series_id:filters.append('s.series_id='+self.literal(query.series_id))
        if query.method_version:filters.append('s.method_version='+self.literal(query.method_version))
        if query.applicability_profile:filters.append('s.applicability_profile='+self.literal(query.applicability_profile))
        if query.province_codes:filters.append('l.province_id IN ('+','.join(self.literal(code) for code in query.province_codes)+')')
        if query.resolution=='3h':filters.append('mod(hour(f.period_start_utc), 3) = 0')
        if query.metrics:
            filters.append('f.metric IN ('+','.join(self.literal(metric) for metric in query.metrics)+')')
        metric_sql = ('SELECT l.province_id,l.name,s.series_id,f.period_start_utc,map_agg(f.metric,f.value) metric_values,'
                      'map_agg(f.metric,f.unit) metric_units,map_agg(f.metric,f.valid_samples) metric_counts FROM '
                      + h.pinned(c,'metric_period')+' f JOIN '+h.pinned(c,'series')+' s ON f.series_id=s.series_id JOIN '
                      + h.pinned(c,'location')+' l ON s.location_id=l.location_id WHERE '+' AND '.join(filters)
                      +' GROUP BY l.province_id,l.name,s.series_id,f.period_start_utc')
        if query.snapshot_only and not one_snapshot_slot:
            metric_sql = ('SELECT * FROM (' + metric_sql + ') ORDER BY row_number() OVER '
                          '(PARTITION BY series_id ORDER BY period_start_utc DESC) FETCH FIRST ROW WITH TIES')
        else:
            metric_sql += ' ORDER BY f.period_start_utc LIMIT 25001'
        metrics = [] if query.metrics == ('aqi',) else h.client.query(metric_sql)
        if len(metrics)>25000:raise DataSourceUnavailable('Dashboard scope exceeds bounded response; narrow filters')
        units={}
        def wire_metric(name):
            field=DashboardTrendRecord.model_fields.get(name)
            return (field.serialization_alias or field.alias or to_camel(name)) if field else to_camel(name)
        for row in metrics:
            if row['province_id'] is None:continue
            timestamp=datetime.fromisoformat(str(row['period_start_utc']).replace('Z','+00:00'))
            when=timestamp.astimezone(VN).date().isoformat() if grain!='hourly' else str(row['period_start_utc'])
            key=(row['province_id'],when)
            if key in multiple_points:continue
            point=points.setdefault(key,dict(province_code=key[0],date=when,aqi=None,pm25=None,pm10=None,o3=None,no2=None,so2=None,co=None))
            for metric,value in row['metric_values'].items():
                if metric in DashboardTrendRecord.model_fields:
                    point[metric]=value
                    point.setdefault('metric_sample_counts',{})[wire_metric(metric)]=row['metric_counts'][metric]
                    units[metric]=row['metric_units'][metric]
            names[row['province_id']]=row['name']
        observed_units=dict(units)
        if source=='cams' and not units:
            # Keep the published model metric groups discoverable across a
            # query gap, while leaving every absent observation absent. Under
            # the unit gate, CAMS is the only approved physical source contract.
            catalog=h.client.query("SELECT metric_code,canonical_unit FROM "+h.pinned(c,'dim_metric')+" WHERE unit_verification_status='verified_source_contract' AND metric_category IN ('pollutant','environmental')")
            for row in catalog:
                if row['metric_code'] in DashboardTrendRecord.model_fields:
                    if not row['canonical_unit'] or row['canonical_unit']=='unknown':raise DataSourceUnavailable('Invalid published physical metric unit')
                    units[row['metric_code']]=row['canonical_unit']
        # Pass an actual datetime for hourly midnight: the DTO's date/datetime
        # union can otherwise parse an ISO midnight string as a date, losing
        # the UTC slot and breaking three-hour selection and API serialization.
        trends=[DashboardTrendRecord(**dict(r,date=instant(r['date']) if grain=='hourly' else r['date'])) for _,r in sorted(points.items())]
        if query.resolution=='3h':
            trends=[r for r in trends if datetime.fromisoformat(str(r.date).replace('Z','+00:00')).astimezone(timezone.utc).hour%3==0]
        latest_by={}
        for r in trends:latest_by[r.province_code]=r
        snapshots=[ProvinceSnapshot(**{k:v for k,v in r.model_dump().items() if k in ProvinceSnapshot.model_fields and k!='province_code'},province_code=code,province_name=names.get(code,code),status=None,
            source=source,spatial_representation='province_area' if source=='cams' else 'city_proxy',published_release_id=c['publication_id'],series_id=identities.get(code,{}).get('series_id'),location_id=identities.get(code,{}).get('location_id'),aqi_method_version=identities.get(code,{}).get('method_version'),aqi_origin=identities.get(code,{}).get('aqi_origin'),quality_status=identities.get(code,{}).get('quality_status'),applicability_profile=identities.get(code,{}).get('applicability_profile'),coverage=identities.get(code,{}).get('coverage_ratio')) for code,r in latest_by.items()]
        pretty={'ug/m3':'µg/m³','mg/m2':'mg/m²','degC':'°C'}
        metric_meta={wire_metric(k):MetricMetadata(unit=pretty.get(v,v),quantity=k) for k,v in units.items()}
        if grain in ('hourly','daily','monthly'):
            from app.repositories.gold.colors import concentration_metadata
            for k,v in concentration_metadata({'hourly':'hourly_native_samples','daily':'daily_available_sample_mean','monthly':'monthly_sample_weighted_mean'}[grain]).items():
                if k in metric_meta and metric_meta[k].unit=='µg/m³':metric_meta[k]=v
        metric_meta['aqi']=MetricMetadata(unit='AQI',quantity='index',conversion_method='mean_eligible_daily_aqi' if grain in ('monthly','yearly') else 'source_daily_or_hourly_method')
        metadata=DashboardMetadata(source=source,generation=c['publication_id'],published_release_id=c['publication_id'],start=start,end=end,
            snapshot_date=latest,metrics=metric_meta,temporal_aggregation=grain,
            environmental_status='ready' if any(k in observed_units for k in ('t2m','d2m','sp','mslp','u10','v10')) else 'empty',cadence_hours=(3 if query.resolution=='3h' else 1) if source=='cams' else None,
            published_timeline_id=c['publication_id'],published_release_ids=[c['publication_id']],compatibility_id=source,
            missing_scopes=[{'series_id':sid,'reason':'unverified_geographic_mapping'} for sid in sorted(unmapped)]+[{'province_id':key[0],'period_start':str(key[1]),'series_ids':sorted(s for s in ids if s),'reason':'multiple_provider_sampling_points_select_series'} for key,ids in sorted(multiple_points.items())],
            source_provenance=[point_catalog[sid] for sid in sorted(point_catalog)],
            support_sources=c.get('source_availability',[]),
            sampling_note='Provider request-point snapshots; province association does not establish province-wide coverage. Select one series when points overlap.' if source=='api_ninjas' else None,
            observation_start=instant(bounds['lo']).isoformat(),observation_end=(instant(bounds['period_end']).isoformat() if bounds.get('period_end') else (latest_instant+timedelta(hours=1) if grain=='hourly' else latest_instant+timedelta(days=1)).isoformat()),available_years=list(range(int(str(bounds['lo'])[:4]),int(latest[:4])+1)),query_start=query.start,query_end=query.end,
            timezone='Asia/Ho_Chi_Minh',minimum_spatial_coverage=None,minimum_monthly_coverage=None,
            note='Clean Lakehouse. Month/year AQI is the arithmetic mean of eligible daily AQI. Unknown units remain unavailable.')
        return DashboardData(province_snapshots=snapshots,dashboard_trend_records=[] if query.snapshot_only else trends,emission_records=[],emission_sectors=[],metadata=metadata)

    @staticmethod
    def literal(value):
        from app.repositories.sql import literal
        return literal(value)
