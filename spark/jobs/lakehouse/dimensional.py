"""Gold star projection. Scientific computations stay in their validated engines.

All projections are staged before one publication activation. No backend reads
the internal metric staging product. Unknown physical units remain unknown.
"""
from core import table
from datetime import date, datetime, time, timedelta, timezone

# The Spark image runs Python 3.8, which has no standard-library zoneinfo.
# Vietnam has used UTC+7 throughout the supported data range (2003 onward).
VIETNAM_TZ = timezone(timedelta(hours=7))

POLLUTANTS=('pm1','pm25','pm10','co','no2','so2','o3','co_column','no2_column','so2_column','o3_column','aod550')


def materialize(spark, changed_sources=None, affected_series=None, full_reference=False,
                cams_window=None, validate_all=True):
    from pyspark.sql import functions as F
    from incremental import reconcile
    from core import KEYS
    measurements={'fact_pollutant_measurement','fact_environmental_measurement','fact_pollutant_iaqi','fact_data_quality','fact_regulatory_exceedance'}
    changed=set(changed_sources) if changed_sources is not None else None
    if cams_window is not None and (changed != {'cams'} or affected_series is None or full_reference):
        raise ValueError('Bounded CAMS projection requires an incremental CAMS-only scope')
    metrics={}
    def sql(query):return spark.sql(query)
    def replace(name,df):
        if changed is not None:
            if name=='fact_emission' and 'emissions' not in changed:return
            if name in measurements and not changed.intersection({'waqi','cams','providers'}):return
        scope=None
        if affected_series is not None and name in measurements:
            scope=F.col('series_id').isin(affected_series)
            if cams_window is not None:
                start,end=cams_window
                if start is None or end is None or start>=end:
                    raise ValueError('Invalid CAMS projection window')
                year_end=date((end-timedelta(days=1)).year+1,1,1)
                if name in ('fact_pollutant_measurement','fact_environmental_measurement','fact_pollutant_iaqi'):
                    def utc_midnight(day):
                        return datetime.combine(day,time.min,VIETNAM_TZ).astimezone(timezone.utc)
                    clock=F.col('period_start_utc')
                    in_chunk=(clock>=F.lit(utc_midnight(start))) & (clock<F.lit(utc_midnight(end)))
                    # A chunk recomputes complete calendar-year aggregates. Keep
                    # those years in scope so corrections and deletions reconcile.
                    in_year=(clock>=F.lit(utc_midnight(date(start.year,1,1)))) & (clock<F.lit(utc_midnight(year_end)))
                    scope=scope & (((F.col('granularity')=='hourly') & in_chunk) |
                                   ((F.col('granularity')!='hourly') & in_year))
                elif name=='fact_regulatory_exceedance':
                    scope=scope & (F.col('local_date')>=F.lit(date(start.year,1,1))) & (F.col('local_date')<F.lit(year_end))
                else:
                    scope=scope & (F.col('local_date')>=F.lit(start)) & (F.col('local_date')<F.lit(end))
            df=df.where(scope)
        target=spark.table(table(name)).schema
        if name.startswith('dim_'):
            # Iceberg validates the optimized UNION schema. Spark's dedup rule
            # can widen nullability *after* analysis, defeating a coalesce fix.
            # Compact dimensions have a deliberate bounded materialization.
            data=df.select(*target.fieldNames()).limit(100001).collect()
            if len(data)>100000:raise ValueError('Dimension exceeds bounded materialization budget: '+name)
            df=spark.createDataFrame([r.asDict(recursive=True) for r in data],target)
        required=[f.name for f in spark.table(table(name)).schema if not f.nullable and df.schema[f.name].nullable]
        if required:
            if df.where(' OR '.join(c+' IS NULL' for c in required)).limit(1).count():raise ValueError('NULL required dimensional field: '+name)
            # UNION/dedup can widen Spark's nullability even when every source
            # row was validated. Coalesce narrows schema without changing data.
            for col in required:
                if df.schema[col].dataType.simpleString()=='string':df=df.withColumn(col,F.coalesce(F.col(col),F.lit('__validated_non_null__')))
        if full_reference:
            if changed_sources is not None or affected_series is not None:
                raise ValueError('Full reference requires the complete source inventory')
            df.select(*target.fieldNames()).writeTo(table(name)).overwrite(F.lit(True))
        else:
            metrics[name]=reconcile(spark,table(name),df,KEYS[name],scope)
    series=table('series');location=table('location');geo=table('geography');stage=table('metric_period')
    source_id="sha2(dataset_id,256)"
    method_id="sha2(concat_ws('|',method_version,aqi_origin,applicability_profile),256)"
    replace('dim_source',sql("SELECT DISTINCT "+source_id+" source_id,dataset_id,source_system,cast(NULL AS STRING) dataset_version,CASE WHEN source_system='cams' THEN 'model' ELSE 'provider' END source_type,CASE WHEN dataset_id='waqi/historical' THEN 'csv_archive' WHEN source_system='cams' THEN 'grib_archive' ELSE 'api_snapshot' END collection_method,temporal_support temporal_resolution,aqi_origin data_origin FROM "+series).unionByName(sql("SELECT DISTINCT sha2(dataset_id,256) source_id,dataset_id,'climate_trace' source_system,cast(NULL AS STRING) dataset_version,'emission_inventory' source_type,'csv_archive' collection_method,'source_reporting_period' temporal_resolution,'reported' data_origin FROM "+table('emission'))))
    replace('dim_location',sql("SELECT location_id,CASE WHEN spatial_representation='city_proxy' THEN 'city_proxy' ELSE location_grain END location_type,province_id,get_json_object(metadata_json,'$.source_key') source_location_id,latitude,longitude,name display_name,mapping_status geographic_mapping_status,spatial_representation,cast(NULL AS DATE) valid_from,cast(NULL AS DATE) valid_until,metadata_json FROM "+location))
    replace('dim_admin_unit',sql("SELECT sha2(concat_ws('|',province_id,geography_id),256) admin_unit_id,province_id admin_code,max(name) admin_name,'province' admin_level,cast(NULL AS STRING) parent_admin_unit_id,geography_id boundary_version,cast(NULL AS DATE) valid_from,cast(NULL AS DATE) valid_until FROM "+geo+" GROUP BY province_id,geography_id"))
    replace('dim_boundary',sql("SELECT sha2(concat_ws('|',geography_id,component_id),256) boundary_id,sha2(concat_ws('|',province_id,geography_id),256) admin_unit_id,g.* FROM "+geo+" g"))
    replace('dim_aqi_method',sql("SELECT DISTINCT "+method_id+" method_id,method_version method_name,method_version,aqi_origin,applicability_profile,'versioned_source_contract' calculation_policy FROM "+series))
    replace('dim_series',sql("SELECT series_id,"+source_id+" source_id,location_id,location_grain,spatial_representation,"+method_id+" method_id,applicability_profile,temporal_support,active_from,active_until FROM "+series))
    dates=sql("SELECT min(local_date) lo,max(local_date) hi FROM "+table('aqi_daily')).first()
    if dates.lo is not None:
        calendar=sql("SELECT explode(sequence(DATE '"+str(dates.lo.replace(month=1,day=1))+"',DATE '"+str(dates.hi.replace(month=12,day=31))+"',interval 1 day)) local_date")
        calendar=calendar.selectExpr('local_date',"cast(date_format(local_date,'yyyyMMdd') AS INT) date_id",'day(local_date) day','month(local_date) month','quarter(local_date) quarter','year(local_date) year','day(last_day(local_date)) days_in_month',"(year(local_date)%4=0 AND (year(local_date)%100!=0 OR year(local_date)%400=0)) is_leap_year")
        replace('dim_date',calendar)
    base=spark.table(stage).withColumn('unit_verification_status',F.lit('verified_source_contract')).withColumn('native_value',F.col('value')).withColumn('native_unit',F.col('unit')).withColumn('temporal_support',F.col('aggregation_policy'))
    # IAQI has its own fact: it is never a concentration.
    base=base.withColumn('metric_id',F.sha2(F.concat_ws('|','metric','unit','unit_verification_status'),256))
    pollutant=base.where((F.col('unit')!='AQI') & F.col('metric').isin(*POLLUTANTS))
    environment=base.where((F.col('unit')!='AQI') & ~F.col('metric').isin(*POLLUTANTS))
    components=base.where(F.col('unit')=='AQI')
    # Preserve native weather/concentrations without silently standardizing them.
    native=spark.table(table('observation')).where("quality_status='native_unit_unverified'")
    native=native.selectExpr('series_id',"regexp_replace(metric,'^(concentration_|weather_)','') metric",'granularity','time_start_utc period_start_utc',"time_start_utc + interval 1 hour period_end_utc",'cast(NULL AS DOUBLE) value',"coalesce(native_unit,'unknown') unit",'cast(NULL AS DOUBLE) sum_value',"cast(0 AS INT) valid_samples","cast(1 AS INT) expected_samples",'cast(NULL AS DOUBLE) minimum','cast(NULL AS DOUBLE) maximum','quality_status',"'native_snapshot_unverified_units' aggregation_policy","'provider_snapshot' temporal_support",'native_value','native_unit',"'unverified' unit_verification_status",'lineage_json','metric original_metric')
    # Actual WAQI clocks can have sub-hour timestamps: retain exact sample time.
    # Multiple runs with identical logical sample use Silver's canonical key.
    native=native.withColumn('metric_id',F.sha2(F.concat_ws('|','metric','unit','unit_verification_status'),256))
    pollutant=pollutant.unionByName(native.where("original_metric LIKE 'concentration_%'").drop('original_metric'))
    # Verified API Ninjas concentrations are direct hourly source readings. They
    # stay separate from IAQI and are never inferred from AQI component scores.
    verified_provider=spark.table(table('observation')).where("metric LIKE 'concentration_%' AND quality_status='ok' AND unit='µg/m³' AND value IS NOT NULL")
    verified_provider=verified_provider.selectExpr('series_id',"regexp_replace(metric,'^concentration_','') metric",'granularity','time_start_utc period_start_utc',"time_start_utc + interval 1 hour period_end_utc",'value','unit','value sum_value','cast(1 AS INT) valid_samples','cast(1 AS INT) expected_samples','value minimum','value maximum','quality_status',"'provider_hourly_source_contract' aggregation_policy","'provider_snapshot' temporal_support",'native_value','native_unit',"'verified_source_contract' unit_verification_status",'lineage_json')
    verified_provider=verified_provider.withColumn('metric_id',F.sha2(F.concat_ws('|','metric','unit','unit_verification_status'),256))
    pollutant=pollutant.unionByName(verified_provider)
    environment=environment.unionByName(native.where("original_metric LIKE 'weather_%'").drop('original_metric'))
    for name,df in [('fact_pollutant_measurement',pollutant),('fact_environmental_measurement',environment),('fact_pollutant_iaqi',components)]:replace(name,df)
    metric_rows=pollutant.unionByName(environment).unionByName(components)
    metric_dim=metric_rows.selectExpr('metric_id','metric metric_code','metric metric_name',"CASE WHEN unit='AQI' THEN 'pollutant_iaqi' WHEN metric IN ("+','.join("'"+p+"'" for p in POLLUTANTS)+") THEN 'pollutant' ELSE 'environmental' END metric_category","CASE WHEN unit_verification_status='unverified' THEN cast(NULL AS STRING) ELSE unit END canonical_unit","CASE WHEN unit='AQI' THEN 'index' ELSE 'physical_quantity' END value_kind","'source_specific_no_cross_series_aggregation' temporal_aggregation_policy",'unit_verification_status').dropDuplicates(['metric_id'])
    emission=spark.table(table('emission')).withColumn('dataset_source_id',F.sha2('dataset_id',256)).withColumn('metric_id',F.sha2(F.concat_ws('|',F.lit('emission'),F.col('gas'),F.coalesce('unit',F.lit('unknown')),F.col('unit_status')),256))
    replace('fact_emission',emission)
    emetrics=emission.selectExpr('metric_id','gas metric_code','gas metric_name',"'emission' metric_category",'unit canonical_unit',"'signed_reported_quantity' value_kind","'sum_within_one_aggregation_level' temporal_aggregation_policy",'unit_status unit_verification_status').dropDuplicates(['metric_id'])
    overall=sql("SELECT sha2('aqi|AQI|verified_source_contract',256) metric_id,'aqi' metric_code,'Overall AQI' metric_name,'aqi' metric_category,'AQI' canonical_unit,'index' value_kind,'versioned_source_method' temporal_aggregation_policy,'verified_source_contract' unit_verification_status")
    replace('dim_metric',metric_dim.unionByName(emetrics).unionByName(overall))
    replace('fact_data_quality',sql("SELECT series_id,local_date,expected_hours expected_observations,valid_hours valid_observations,coverage_ratio,CASE WHEN value_kind='model_daily_aqi' THEN 'spatial_area' WHEN value_kind='native_daily_aqi' THEN 'native_availability' ELSE 'valid_hour_slots' END coverage_kind,is_eligible,quality_status,missing_reason,policy_version FROM "+table('aqi_daily')))
    # Existing source contracts do not certify interval means/reference volume.
    # Materialize unavailable evidence explicitly, never a compliance verdict.
    replace('fact_regulatory_exceedance',sql("SELECT series_id,metric_id,cast(from_utc_timestamp(period_start_utc,'Asia/Ho_Chi_Minh') AS DATE) local_date,'qcvn05-table1-v1' standard_version,'24h' averaging_window,cast(NULL AS DOUBLE) evaluated_concentration,cast(NULL AS DOUBLE) threshold,cast(NULL AS BOOLEAN) exceedance,cast(NULL AS DOUBLE) duration_hours,cast(valid_samples AS DOUBLE)/nullif(expected_samples,0) coverage_ratio,'unavailable' quality_status,'unverified_regulatory_interval_or_reference_volume' missing_reason,'model_diagnostic_not_measured_compliance' evaluation_kind FROM "+table('fact_pollutant_measurement')+" WHERE granularity='daily' AND unit_verification_status='verified_source_contract' AND metric IN ('pm25','pm10','so2','no2','co','o3')"))
    if validate_all:validate_relationships(spark)
    return metrics


def validate_relationships(spark):
    for fact in ('aqi_hourly','aqi_daily','aqi_period','fact_pollutant_measurement','fact_environmental_measurement','fact_pollutant_iaqi','fact_data_quality','fact_regulatory_exceedance'):
        if spark.table(table(fact)).select('series_id').join(spark.table(table('dim_series')).select('series_id'),'series_id','left_anti').limit(1).count():raise ValueError('Orphan series in '+fact)
    for dimension,key in [('dim_source','source_id'),('dim_location','location_id'),('dim_aqi_method','method_id')]:
        if spark.table(table('dim_series')).select(key).join(spark.table(table(dimension)).select(key),key,'left_anti').limit(1).count():raise ValueError('Orphan '+key)
    for fact in ('fact_pollutant_measurement','fact_environmental_measurement','fact_pollutant_iaqi','fact_emission','fact_regulatory_exceedance'):
        if spark.table(table(fact)).select('metric_id').join(spark.table(table('dim_metric')).select('metric_id'),'metric_id','left_anti').limit(1).count():raise ValueError('Orphan metric in '+fact)
