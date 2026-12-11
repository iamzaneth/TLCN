"""Single AQ Lakehouse history contract. One publication, exact Silver/Gold pins."""
import base64
from datetime import date,datetime,time,timedelta,timezone
import hashlib
import json
from app.repositories.base import DataSourceUnavailable
from app.repositories.sql import literal, timestamp as sql_timestamp

VN=timezone(timedelta(hours=7))
SILVER={'input_file','geography','location','series','cams_grid','cams_cube','observation','emission','spatial_weight','change_event'}
GOLD={'fact_aqi_hourly','fact_aqi_daily','fact_aqi_period','stg_metric_period','dim_location','dim_admin_unit','dim_boundary','dim_source','dim_series','dim_metric','dim_aqi_method','dim_date','fact_pollutant_measurement','fact_environmental_measurement','fact_pollutant_iaqi','fact_emission','fact_data_quality','fact_regulatory_exceedance'}
VERIFIED_METRIC_FACTS = ('fact_pollutant_measurement', 'fact_environmental_measurement', 'fact_pollutant_iaqi')

class HistoryRepository:
    def __init__(self,client):self.client=client

    def resolve(self,publication_id=None):
        legacy_inputs = "CASE WHEN json_extract(p.validation_json, '$.source_availability_v1') IS NULL THEN p.inputs_json END AS inputs_json"
        if publication_id:
            result=self.client.query('SELECT p.publication_id,p.snapshots_json,p.validation_json,'+legacy_inputs+' FROM iceberg.aq_gold.publication p WHERE p.publication_id='+literal(publication_id))
        else:result=self.client.query("SELECT c.publication_id,c.snapshots_json,p.validation_json,"+legacy_inputs+" FROM iceberg.aq_gold.current c JOIN iceberg.aq_gold.publication p ON p.publication_id=c.publication_id AND p.snapshots_json=c.snapshots_json WHERE c.channel='history'")
        if not result:raise DataSourceUnavailable('No completed Lakehouse history publication', 'history_publication_not_found' if publication_id else 'history_not_initialized')
        if len(result)!=1:raise DataSourceUnavailable('Ambiguous Lakehouse history publication','history_publication_ambiguous')
        try:
            record=dict(result[0]);pins=json.loads(record['snapshots_json'])
            validation=json.loads(record.get('validation_json','{}'))
            if not validation.get('_activation_eligible',True) or validation.get('failure_probe_only'):raise ValueError('Failed staging publication is not readable')
            expected={'nessie.aq_silver.'+n for n in SILVER}|{'nessie.aq_gold.'+n for n in GOLD}
            if set(pins)!=expected or any(type(v) is not int or v<=0 for v in pins.values()):raise ValueError('Incomplete publication')
            record['snapshots']=pins
            record['dashboard_bounds'] = validation.get('dashboard_bounds_v1')
            availability = validation.get('source_availability_v1')
            if availability is None:
                inputs=json.loads(record.get('inputs_json','{}'))
                if not isinstance(inputs,dict):raise ValueError('Invalid publication inputs')
                availability=[dict(scope=scope,**entry['source_availability']) for scope,entry in inputs.items() if isinstance(entry,dict) and isinstance(entry.get('source_availability'),dict)]
            if not isinstance(availability, list) or any(not isinstance(entry, dict) for entry in availability):
                raise ValueError('Invalid publication source availability')
            # A retained combined acquisition inventory remains provenance.
            # Once both provider-specific scopes exist, their current readiness
            # replaces its aggregate display; otherwise an old "all available"
            # entry contradicts an explicitly unavailable optional provider.
            record['source_availability']=[entry for entry in availability if not (
                entry.get('source')=='all' and entry['scope'].endswith(':all') and
                all(any(other['scope']==entry['scope'][:-3]+source and other.get('source')==source
                        for other in availability) for source in ('waqi','api_ninjas')))]
            return record
        except (KeyError,TypeError,ValueError) as exc:raise DataSourceUnavailable('Invalid Lakehouse publication manifest','history_publication_invalid') from exc

    def pinned(self,context,name):
        aliases={'aqi_hourly':'fact_aqi_hourly','aqi_daily':'fact_aqi_daily','aqi_period':'fact_aqi_period','emission':'fact_emission','geography':'dim_boundary'}
        if name=='series':
            return '(SELECT s.series_id,src.dataset_id,src.source_system,s.location_id,s.location_grain,m.method_version,m.aqi_origin,s.spatial_representation,s.temporal_support,s.applicability_profile,s.active_from,s.active_until FROM '+self.pinned(context,'dim_series')+' s JOIN '+self.pinned(context,'dim_source')+' src ON s.source_id=src.source_id JOIN '+self.pinned(context,'dim_aqi_method')+' m ON s.method_id=m.method_id)'
        if name=='location':
            return '(SELECT location_id,location_type location_grain,display_name name,province_id,latitude,longitude,geographic_mapping_status mapping_status,spatial_representation,metadata_json FROM '+self.pinned(context,'dim_location')+')'
        if name=='metric_period':
            cols='series_id,metric,granularity,period_start_utc,period_end_utc,value,unit,sum_value,valid_samples,expected_samples,minimum,maximum,quality_status,aggregation_policy,lineage_json'
            return '('+' UNION ALL '.join('SELECT '+cols+' FROM '+self.pinned(context,t)+" WHERE unit_verification_status='verified_source_contract'" for t in VERIFIED_METRIC_FACTS)+')'
        name=aliases.get(name,name)
        if name not in SILVER|GOLD:raise ValueError('Unknown Lakehouse product')
        namespace='aq_silver' if name in SILVER else 'aq_gold'
        key='nessie.'+namespace+'.'+name
        return 'iceberg.'+namespace+'.'+name+' FOR VERSION AS OF '+str(context['snapshots'][key])

    def catalog(self,publication_id=None):
        c=self.resolve(publication_id)
        series=self.client.query('SELECT s.*,l.name,l.province_id,l.latitude,l.longitude,l.mapping_status FROM '+self.pinned(c,'series')+' s JOIN '+self.pinned(c,'location')+' l ON s.location_id=l.location_id ORDER BY s.source_system,l.name')
        return dict(publication_id=c['publication_id'],series=series,source_availability=c.get('source_availability',[]))

    def history(self,metric='aqi',granularity='daily',start=None,end=None,location_grain=None,province_id=None,station_id=None,
                source_system=None,series_id=None,method_version=None,publication_id=None,cursor=None,limit=1000,applicability_profile=None,dataset_ids=None,context=None,province_ids=(),dashboard_projection=False,latest_only=False,three_hourly=False,export_client=None):
        if granularity not in ('hourly','daily','monthly','yearly'):raise ValueError('Unsupported granularity')
        if location_grain not in (None,'province','station'):raise ValueError('Unsupported location grain')
        if not 1<=limit<=25000:raise ValueError('Limit must be 1..25000')
        for bound in (start,end):
            if bound:
                if 'T' in str(bound):
                    parsed=datetime.fromisoformat(str(bound).replace('Z','+00:00'))
                    if parsed.tzinfo is None:raise ValueError('Timestamp requires UTC offset')
                    if granularity!='hourly' and parsed.astimezone(VN).time()!=time():raise ValueError('Calendar bounds require Vietnam local midnight or date values')
                else:date.fromisoformat(str(bound))
        if start and end:
            def normalized_bound(bound):
                return (datetime.fromisoformat(str(bound).replace('Z','+00:00')) if 'T' in str(bound)
                        else datetime.combine(date.fromisoformat(str(bound)),time(),VN)).astimezone(timezone.utc)
            if normalized_bound(start)>=normalized_bound(end):raise ValueError('End must follow start, end exclusive')
        filters=[metric,granularity,str(start),str(end),location_grain,province_id,station_id,source_system,series_id,method_version,limit,applicability_profile,dataset_ids]
        if province_ids:filters.append(sorted(province_ids))
        fingerprint=hashlib.sha256(json.dumps(filters).encode()).hexdigest()
        offset = 0
        after = None
        if cursor:
            try:
                if len(cursor)>4096:raise ValueError()
                page=json.loads(base64.urlsafe_b64decode(cursor+'='*((-len(cursor))%4)))
                if page['filter_hash']!=fingerprint or (publication_id and publication_id!=page['publication_id']):raise ValueError()
                publication_id=page['publication_id']
                if page.get('version') == 2:
                    after = page['period_start'], page['series_id']
                    if not all(isinstance(value, str) and value for value in after):
                        raise ValueError()
                elif 'version' not in page and type(page.get('offset')) is int and 0 <= page['offset'] <= 1_000_000:
                    # Existing clients may finish an already-issued page. Every
                    # newly issued cursor advances by the fact's unique key.
                    offset = page['offset']
                else:
                    raise ValueError()
            except (ValueError,TypeError,KeyError) as exc:raise ValueError('Invalid cursor or changed filters') from exc
        if context is not None and publication_id and context['publication_id']!=publication_id:raise ValueError('Publication context mismatch')
        c=context if context is not None else self.resolve(publication_id);conditions=[]
        if province_ids:conditions.append('l.province_id IN ('+','.join(literal(code) for code in sorted(province_ids))+')')
        for field,value in [('s.location_grain',location_grain),('l.province_id',province_id),('s.location_id',station_id),
                ('s.source_system',source_system),('s.series_id',series_id),('s.method_version',method_version),('s.applicability_profile',applicability_profile)]:
            if value is not None:conditions.append(field+'='+literal(value))
        if dataset_ids:conditions.append('s.dataset_id IN ('+','.join(literal(d) for d in dataset_ids)+')')
        identity='s.series_id,s.dataset_id,s.source_system,s.location_id,s.location_grain,s.method_version,s.aqi_origin,s.spatial_representation,s.temporal_support,s.applicability_profile,l.name,l.province_id,l.latitude,l.longitude,l.mapping_status'
        if metric!='aqi':identity=identity.replace('s.temporal_support','f.aggregation_policy temporal_support')
        if metric=='aqi':
            if granularity=='hourly':
                product='aqi_hourly';at='f.hour_start_utc';cols="f.value,f.quality_status,f.missing_reason,f.policy_version,'AQI' unit,'source_hourly_aqi' value_kind,cast(NULL AS DOUBLE) coverage_ratio,'not_applicable' coverage_kind"
                cols+=","+','.join("json_extract_scalar(f.lineage_json,'$."+key+"') "+key for key in ('observed_at_utc','scheduled_at_utc','collected_at_utc','run_id','revision_id','observation_id'))
            elif granularity=='daily':
                product='aqi_daily';at='f.local_date';cols="f.value,f.quality_status,f.missing_reason,f.policy_version,'AQI' unit,f.value_kind,f.coverage_ratio,f.valid_hours,f.expected_hours,CASE WHEN s.source_system='cams' THEN 'spatial_area' WHEN f.value_kind='native_daily_aqi' THEN 'native_availability' ELSE 'valid_hour_slots' END coverage_kind"
            else:
                product='aqi_period';at='f.period_start';conditions.append('f.period_grain='+literal(granularity))
                cols="f.value,f.quality_status,f.policy_version,'AQI' unit,'analytical_mean_daily_aqi' value_kind,f.coverage_ratio,f.valid_days,f.expected_days,f.sum_daily_aqi,f.minimum_daily_aqi,f.maximum_daily_aqi,'eligible_daily_values' coverage_kind"
        else:
            product='metric_period';at='f.period_start_utc';conditions += ['f.metric='+literal(metric),'f.granularity='+literal(granularity)]
            cols="f.value,f.unit,f.quality_status,f.aggregation_policy value_kind,cast(f.valid_samples AS DOUBLE)/nullif(f.expected_samples,0) coverage_ratio,f.valid_samples,f.expected_samples,f.minimum,f.maximum,'source_samples' coverage_kind"
        if dashboard_projection:
            identity = 's.series_id,s.location_id,s.method_version,s.aqi_origin,s.spatial_representation,s.applicability_profile,l.name,l.province_id,l.latitude,l.longitude'
            cols = 'f.value,f.quality_status'
            if product == 'aqi_hourly':
                cols += ',CAST(NULL AS DOUBLE) coverage_ratio'
            else:
                cols += ',f.coverage_ratio'
                if product == 'aqi_period':
                    cols += ',f.valid_days'
        timestamp=product in ('aqi_hourly','metric_period')
        for operator,bound in [('>=',start),('<',end)]:
            if bound:
                instant=datetime.fromisoformat(str(bound).replace('Z','+00:00')) if 'T' in str(bound) else datetime.combine(date.fromisoformat(str(bound)),time(),VN)
                if instant.tzinfo is None:raise ValueError('Timestamp filters require an explicit UTC offset')
                value=(instant.astimezone(timezone.utc).strftime('%Y-%m-%d %H:%M:%S'+('.%f' if instant.microsecond else ''))+' UTC') if timestamp else instant.astimezone(VN).date().isoformat()
                conditions.append(at+operator+('TIMESTAMP ' if timestamp else 'DATE ')+literal(value))
        if after:
            try:
                boundary = sql_timestamp(after[0]) if timestamp else 'DATE ' + literal(date.fromisoformat(after[0]).isoformat())
            except ValueError as exc:
                raise ValueError('Invalid cursor or changed filters') from exc
            # The redundant lower bound enables partition pruning before Trino
            # applies the tie breaker for multiple series in the same slot.
            conditions.append(f'{at} >= {boundary}')
            conditions.append(f'({at} > {boundary} OR ({at} = {boundary} AND f.series_id > {literal(after[1])}))')
        if three_hourly:
            conditions.append(f'mod(hour({at}), 3) = 0')
        sql='SELECT '+identity+','+at+' period_start,'+cols+' FROM '+self.pinned(c,product)+' f JOIN '+self.pinned(c,'series')+' s ON f.series_id=s.series_id JOIN '+self.pinned(c,'location')+' l ON s.location_id=l.location_id'
        if conditions:sql+=' WHERE '+' AND '.join(conditions)
        if export_client is not None:
            return export_client.stream(sql + ' ORDER BY ' + at + ',f.series_id')
        if latest_only:
            sql = 'SELECT * FROM (' + sql + ') ORDER BY row_number() OVER (PARTITION BY series_id ORDER BY period_start DESC) FETCH FIRST ROW WITH TIES'
        else:
            sql += ' ORDER BY ' + at + ',f.series_id'
        if offset:
            sql += ' OFFSET ' + str(offset)
        if not latest_only:
            sql += ' LIMIT ' + str(limit + 1)
        result=self.client.query(sql);next_cursor=None
        if len(result)>limit:
            last = result[limit - 1]
            page = dict(version=2, publication_id=c['publication_id'], filter_hash=fingerprint,
                        period_start=str(last['period_start']), series_id=last['series_id'])
            next_cursor = base64.urlsafe_b64encode(json.dumps(page).encode()).decode().rstrip('=')
        for row in result[:limit]:row.update(metric=metric,granularity=granularity,publication_id=c['publication_id'])
        return dict(publication_id=c['publication_id'],metric=metric,granularity=granularity,rows=result[:limit],next_cursor=next_cursor)

    def emissions(self,gas='co2',aggregation_level='totals',start=None,end=None,publication_id=None,limit=1000):
        if aggregation_level not in ('totals','sectors','subsectors','source'):raise ValueError('Choose exactly one emissions aggregation level')
        if not 1<=limit<=25000:raise ValueError('Invalid emissions limit')
        c=self.resolve(publication_id);filters=['gas='+literal(gas),'aggregation_level='+literal(aggregation_level)]
        if start:filters.append('period_start>=DATE '+literal(start))
        if end:filters.append('period_start<DATE '+literal(end))
        result=self.client.query('SELECT * FROM '+self.pinned(c,'emission')+' WHERE '+' AND '.join(filters)+' ORDER BY period_start,record_id LIMIT '+str(limit+1))
        if len(result)>limit:raise ValueError('Narrow emissions filters; result exceeds bounded response')
        return dict(publication_id=c['publication_id'],rows=result,unit_policy='source_unknown_remains_null',aggregation_level=aggregation_level)

    def geography(self,publication_id=None):
        from shapely import wkb
        from shapely.geometry import mapping
        c=self.resolve(publication_id)
        rows=self.client.query('SELECT geography_id,province_id,component_id,name,component_kind,to_hex(boundary_wkb) geometry_hex FROM '+self.pinned(c,'geography')+' ORDER BY province_id,component_id')
        features=[]
        for r in rows:
            features.append(dict(type='Feature',geometry=mapping(wkb.loads(bytes.fromhex(r['geometry_hex']))),
                properties={k:r[k] for k in ('province_id','component_id','name','component_kind','geography_id')}))
        return dict(type='FeatureCollection',features=features,publication_id=c['publication_id'])

    def quality(self,publication_id=None):
        c=self.resolve(publication_id)
        result=self.client.query('SELECT s.dataset_id,s.source_system,s.location_grain,f.quality_status,count(*) days,count_if(f.is_eligible) reported_days,sum(f.valid_observations) valid_hours,sum(f.expected_observations) expected_hours FROM '+self.pinned(c,'fact_data_quality')+' f JOIN '+self.pinned(c,'series')+' s ON s.series_id=f.series_id GROUP BY s.dataset_id,s.source_system,s.location_grain,f.quality_status')
        return dict(publication_id=c['publication_id'],rows=result,source_availability=c['source_availability'])

    def regulatory_evidence(self,start,end,province_id=None,publication_id=None,limit=1000):
        if not 1<=limit<=25000:raise ValueError('Invalid evidence limit')
        if date.fromisoformat(str(end))<=date.fromisoformat(str(start)):raise ValueError('End must follow start')
        c=self.resolve(publication_id)
        filters=['f.local_date>=DATE '+literal(start),'f.local_date<DATE '+literal(end)]
        if province_id:filters.append('l.province_id='+literal(province_id))
        rows=self.client.query('SELECT f.*,l.province_id,s.source_system,m.metric_code,m.canonical_unit FROM '+self.pinned(c,'fact_regulatory_exceedance')+' f JOIN '+self.pinned(c,'dim_metric')+' m ON f.metric_id=m.metric_id JOIN '+self.pinned(c,'series')+' s ON f.series_id=s.series_id JOIN '+self.pinned(c,'location')+' l ON s.location_id=l.location_id WHERE '+' AND '.join(filters)+' ORDER BY f.local_date,f.series_id,f.metric_id LIMIT '+str(limit+1))
        if len(rows)>limit:raise ValueError('Narrow evidence filters')
        return dict(publication_id=c['publication_id'],rows=rows,note='Unavailable model/native interval evidence is not a compliance finding.')


    def categories(self,publication_id=None):
        # Only consume a category already emitted by the source's daily method.
        # No category is invented for provider values or month/year means, and
        # this is never a regulatory concentration exceedance calculation.
        c=self.resolve(publication_id)
        result=self.client.query("SELECT s.dataset_id,s.source_system,s.method_version,json_extract_scalar(f.lineage_json,'$.category') category,count(*) days FROM "+self.pinned(c,'aqi_daily')+" f JOIN "+self.pinned(c,'series')+" s ON s.series_id=f.series_id WHERE f.is_eligible AND f.value IS NOT NULL GROUP BY s.dataset_id,s.source_system,s.method_version,json_extract_scalar(f.lineage_json,'$.category')")
        return dict(publication_id=c['publication_id'],rows=result,scope='Source daily AQI categories only; unclassified remains NULL; not QCVN exceedance')
