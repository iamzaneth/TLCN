"""Canonical scalar -> daily AQI and sufficient-statistic calendar products."""
from datetime import date,datetime,timedelta,timezone
import math
import json
from core import rows,table,upsert,encoded,identity
from sources import instant,VN,UTC


def periods(daily,policy):
    groups={};seen=set()
    for row in daily:
        key=(row['series_id'],row['local_date'])
        if key in seen:raise ValueError('Duplicate daily AQI')
        seen.add(key)
        for grain in ('monthly','yearly'):
            day=row['local_date'];lo=day.replace(day=1) if grain=='monthly' else date(day.year,1,1)
            hi=(lo.replace(day=28)+timedelta(days=4)).replace(day=1) if grain=='monthly' else date(day.year+1,1,1)
            groups.setdefault((row['series_id'],grain,lo,hi),[]).append(row)
    output=[]
    for (sid,grain,lo,hi),group in groups.items():
        if len({r['policy_version'] for r in group})>1:raise ValueError('Daily policy changed inside series/period; rebuild the complete affected history')
        values=[r['value'] for r in group if r['is_eligible'] and r['value'] is not None]
        if any(isinstance(v,bool) or not math.isfinite(v) or v<0 for v in values):raise ValueError('Invalid daily value')
        n=len(values);expected=(hi-lo).days;coverage=n/expected
        ok=n>=policy['minimum_valid_days'] and coverage>=policy['minimum_coverage']
        output.append(dict(series_id=sid,period_grain=grain,period_start=lo,period_end=hi,
            sum_daily_aqi=math.fsum(values),valid_days=n,expected_days=expected,coverage_ratio=coverage,
            value=math.fsum(values)/n if ok else None,minimum_daily_aqi=min(values) if values else None,
            maximum_daily_aqi=max(values) if values else None,quality_status='complete' if n==expected else 'empty' if n==0 else 'partial' if ok else 'insufficient',
            policy_version=identity(policy),lineage_json=encoded({'policy':policy,'daily_policy_versions':sorted({r['policy_version'] for r in group})})))
    return output


def selected_provider(observations,source,end_local=None,conflict_policy='reject',conflicts=None):
    """One canonical reading/hour. No implicit conflicting retry acceptance.

    Exact logical retries agree on value/QC; a changed value requires an explicit
    supersedes_revision_id. Withdrawn selected rows remain tombstones.
    """
    from quality import resolve_revision,quarantine_revision
    if conflict_policy not in ('reject','quarantine_identity'):raise ValueError('Unsupported conflict policy')
    groups={}
    for row in observations:
        clock=instant(row['observed_at_utc'] if source=='waqi' else row['scheduled_at_utc'])
        if end_local is not None and clock.astimezone(VN).date()>=end_local:continue
        groups.setdefault((row['series_id'],clock),[]).append(row)
    logical={}
    for key,group in groups.items():
        try:
            row=resolve_revision(group)
            ancestors=row.pop('_supersession_ancestors',[])
            if ancestors:
                lineage=json.loads(row['lineage_json']);lineage['supersession_ancestors']=ancestors
                row=dict(row,lineage_json=encoded(lineage))
            logical[key]=row
        except ValueError as exc:
            if conflict_policy!='quarantine_identity' or 'Ambiguous provider correction' not in str(exc):raise
            logical[key]=quarantine_revision(group)
            if conflicts is not None:conflicts.append(dict(series_id=key[0],clock=key[1],revision_id=logical[key]['revision_id']))
    slots={}
    for (sid,clock),row in logical.items():
        slot=clock.replace(minute=0,second=0,microsecond=0);key=(sid,slot)
        old=slots.get(key)
        if old is None or clock>old[0]:slots[key]=(clock,row)
    return [(sid,slot,row) for (sid,slot),(_,row) in sorted(slots.items())]


def daily_provider(selected,inventory,start,end,policy):
    groups={};hourly=[]
    for sid,slot,row in selected:
        day=slot.astimezone(VN).date()
        if not start<=day<end:continue
        good=row['quality_status'] in policy['accepted_qc'] and row['value'] is not None
        if good and (isinstance(row['value'],bool) or not math.isfinite(row['value']) or row['value']<0):raise ValueError('Invalid provider AQI')
        groups.setdefault((sid,day),[]).append(row)
        lineage=json.loads(row['lineage_json'])
        lineage.update({key:instant(row[key]).isoformat() if row.get(key) is not None else None
            for key in ('observed_at_utc','scheduled_at_utc','collected_at_utc')})
        lineage.update({key:row.get(key) for key in ('run_id','revision_id','observation_id')})
        hourly.append(dict(series_id=sid,hour_start_utc=slot,value=float(row['value']) if good else None,
            quality_status='valid' if good else row['quality_status'],missing_reason=row.get('missing_reason'),
            policy_version=identity(policy),lineage_json=encoded(lineage)))
    daily=[]
    for descriptor in inventory:
        sid=descriptor['series_id']
        if descriptor['active_from'] is None:raise ValueError('Explicit provider activation date required')
        day=max(start,descriptor['active_from']);until=min(end,descriptor['active_until'] or end)
        while day<until:
            group=groups.get((sid,day),[])
            valid=[r['value'] for r in group if r['value'] is not None and r['quality_status'] in policy['accepted_qc']]
            count=len(valid);expected=policy['expected_hours'];ok=count>=policy['minimum_valid_hours']
            total=math.fsum(valid)
            daily.append(dict(series_id=sid,local_date=day,value=total/count if ok else None,
                value_kind='provider_daily_hourly_mean',sum_hourly_aqi=total,valid_hours=count,expected_hours=expected,
                coverage_ratio=count/expected,coverage_kind='valid_hour_slots',is_eligible=ok,quality_status='complete' if count==expected else 'empty' if count==0 else 'partial' if ok else 'insufficient',
                missing_reason=None if ok else 'no_valid_slots' if count==0 else 'insufficient_valid_slots',
                policy_version=identity(policy),lineage_json=encoded({'selected_revisions':[r['revision_id'] for r in group],'policy':policy})))
            day+=timedelta(days=1)
    return hourly,daily


def native(spark):
    from pyspark.sql import functions as F
    from core import frame,KEYS
    from incremental import reconcile
    ids=[r.series_id for r in spark.table(table('series')).where("dataset_id='waqi/historical'").select('series_id').collect()]
    obs=spark.table(table('observation')).where("granularity='daily'")
    obs=obs.where(F.col('series_id').isin(ids))
    daily=[];metrics=[]
    for row in obs.collect():
        r=row.asDict();good=r['quality_status']=='ok' and r['value'] is not None
        if r['metric']=='aqi':
            daily.append(dict(series_id=r['series_id'],local_date=r['local_date'],value=r['value'] if good else None,
                value_kind='native_daily_aqi',sum_hourly_aqi=None,valid_hours=None,expected_hours=None,
                coverage_ratio=None,coverage_kind='native_availability',is_eligible=good,quality_status='valid' if good else 'missing',missing_reason=r['missing_reason'],
                policy_version='waqi-native-overall-only-v1',lineage_json=r['lineage_json']))
        else:
            metrics.append(dict(series_id=r['series_id'],metric=r['metric'],granularity='daily',period_start_utc=r['time_start_utc'],
                period_end_utc=r['time_start_utc']+timedelta(days=1),value=r['value'],unit=r['unit'],sum_value=r['value'],valid_samples=int(good),expected_samples=1,
                minimum=r['value'],maximum=r['value'],quality_status=r['quality_status'],aggregation_policy='native_daily_provider_component',lineage_json=r['lineage_json']))
    reconcile(spark,table('aqi_daily'),frame(spark,'aqi_daily',daily),KEYS['aqi_daily'],F.col('series_id').isin(ids))
    reconcile(spark,table('metric_period'),frame(spark,'metric_period',metrics),KEYS['metric_period'],F.col('series_id').isin(ids) & (F.col('granularity')=='daily') & (F.col('unit')=='AQI'))
    return {'native_daily':len(daily),'eligible_native_daily':sum(r['is_eligible'] for r in daily),'native_component_days':len(metrics)}


def aggregate(spark,policy,affected_series=None,affected_years=None):
    """Recompute complete affected calendar years from canonical daily state.

    Years outside impacted scopes are untouched. A day correction never rolls up
    just the latest batch or averages month means.
    """
    from pyspark.sql import functions as F
    daily=spark.table(table('aqi_daily'))
    if affected_series is not None:daily=daily.where(F.col('series_id').isin(affected_series))
    if affected_years is not None:daily=daily.where(F.year('local_date').isin(affected_years))
    daily_rows=[r.asDict() for r in daily.collect()]
    # Include explicitly affected empty series/year scopes to remove withdrawn periods.
    ids=affected_series if affected_series is not None else sorted({r['series_id'] for r in daily_rows})
    years=affected_years if affected_years is not None else sorted({r['local_date'].year for r in daily_rows})
    scope=None
    if affected_series is not None:scope=F.col('series_id').isin(ids)
    if affected_years is not None:
        bound=F.year('period_start').isin(years)
        scope=bound if scope is None else scope & bound
    output=periods(daily_rows,policy)
    from core import frame,KEYS
    from incremental import reconcile
    changes=reconcile(spark,table('aqi_period'),frame(spark,'aqi_period',output),KEYS['aqi_period'],scope)
    return {'aqi_period_rows':len(output),'recomputed_years':years,'series':len(ids),'changes':changes}


def metric_aggregates(spark, affected_series=None, affected_years=None):
    # Standardized scalar units only. Provider IAQI stays AQI components; unknown
    # native concentration units never enter this standardized read product.
    from pyspark.sql import functions as F
    base=spark.table(table('metric_period')).where("granularity='hourly' AND unit<>'AQI' AND metric NOT IN ('wind_vector_speed','wind_from_direction')")
    if affected_series is not None:base=base.where(F.col('series_id').isin(affected_series))
    if affected_years is not None:base=base.where(F.year(F.from_utc_timestamp('period_start_utc','Asia/Ho_Chi_Minh')).isin(affected_years))
    output=[]
    for grain in ('daily','monthly','yearly'):
        shifted=F.from_utc_timestamp('period_start_utc','Asia/Ho_Chi_Minh')
        unit='day' if grain=='daily' else 'month' if grain=='monthly' else 'year'
        # Fixed temporal order makes the floating reduction independent of
        # Iceberg file layout, chunk order, Spark partitions and retries. Group
        # state is bounded by one series/metric/calendar year (<=8,784 samples).
        ordered_sum=F.expr("CASE WHEN count(value)=0 THEN cast(NULL AS DOUBLE) ELSE aggregate(sort_array(collect_list(CASE WHEN value IS NOT NULL THEN named_struct('at',period_start_utc,'v',value) END)),cast(0 AS DOUBLE),(acc,x)->acc+x.v) END")
        grouped=base.withColumn('_period',F.date_trunc(unit,shifted)).groupBy('series_id','metric','unit','_period').agg(
            ordered_sum.alias('sum_value'),F.count('value').alias('valid'),F.min('value').alias('minimum'),F.max('value').alias('maximum'))
        for row in grouped.collect():
            lo=row['_period'].replace(tzinfo=VN)
            hi=lo+timedelta(days=1) if grain=='daily' else (lo.replace(day=28)+timedelta(days=4)).replace(day=1) if grain=='monthly' else lo.replace(year=lo.year+1)
            expected=int((hi-lo).total_seconds()/3600);n=row['valid'];total=row['sum_value']
            output.append(dict(series_id=row['series_id'],metric=row['metric'],granularity=grain,period_start_utc=lo.astimezone(UTC),period_end_utc=hi.astimezone(UTC),
                value=total/n if n else None,unit=row['unit'],sum_value=total,valid_samples=n,expected_samples=expected,
                minimum=row['minimum'],maximum=row['maximum'],quality_status='complete' if n==expected else 'partial' if n else 'empty',
                aggregation_policy='mean_instantaneous_samples_not_regulatory_window',lineage_json=encoded({'calendar_timezone':'Asia/Ho_Chi_Minh'})))
    from atmosphere import wind_rows
    # Pair coincident components before aggregation. Independent component
    # counts would invent a vector when one component is missing at a time.
    u=base.where("metric='u10' AND unit='m/s' AND value IS NOT NULL AND get_json_object(lineage_json,'$.wind_earth_relative')='true'")
    v=base.where("metric='v10' AND unit='m/s' AND value IS NOT NULL AND get_json_object(lineage_json,'$.wind_earth_relative')='true'")
    pairs=u.alias('u').join(v.alias('v'),['series_id','granularity','period_start_utc','period_end_utc']).select('series_id','period_start_utc','period_end_utc',F.col('u.value').alias('u'),F.col('v.value').alias('v'))
    vectors=[]
    for grain,unit in [('daily','day'),('monthly','month'),('yearly','year')]:
        ordered=lambda component:F.expr("aggregate(sort_array(collect_list(named_struct('at',period_start_utc,'v',"+component+"))),cast(0 AS DOUBLE),(acc,x)->acc+x.v)")
        grouped=pairs.withColumn('_period',F.date_trunc(unit,F.from_utc_timestamp('period_start_utc','Asia/Ho_Chi_Minh'))).groupBy('series_id','_period').agg(ordered('u').alias('u'),ordered('v').alias('v'),F.count('*').alias('n'))
        for row in grouped.collect():
            lo=row['_period'].replace(tzinfo=VN)
            hi=lo+timedelta(days=1) if grain=='daily' else (lo.replace(day=28)+timedelta(days=4)).replace(day=1) if grain=='monthly' else lo.replace(year=lo.year+1)
            expected=int((hi-lo).total_seconds()/3600)
            for component in ('u','v'):
                value=row[component]/row['n']
                vectors.append(dict(series_id=row['series_id'],metric=component+'10',granularity=grain,period_start_utc=lo.astimezone(UTC),period_end_utc=hi.astimezone(UTC),value=value,unit='m/s',sum_value=row[component],valid_samples=row['n'],expected_samples=expected,minimum=None,maximum=None,quality_status='complete' if row['n']==expected else 'partial',aggregation_policy='coincident_vector_mean',lineage_json=encoded({'wind_earth_relative':True,'u_sum':row['u'],'v_sum':row['v'],'paired_samples':row['n']})))
    for row in wind_rows(vectors):
        provenance=json.loads(row['lineage_json'])
        count=provenance['u']['paired_samples']
        row.update(valid_samples=count if row['value'] is not None else 0,minimum=None,maximum=None,sum_value=None,
                   aggregation_policy='speed_direction_of_mean_coincident_vector',
                   quality_status='complete' if count==row['expected_samples'] else 'partial' if row['value'] is not None else 'unavailable')
        output.append(row)
    from core import frame,KEYS
    from incremental import reconcile
    scope=F.col('granularity')!='hourly'
    if affected_series is not None:scope=scope & F.col('series_id').isin(affected_series)
    if affected_years is not None:scope=scope & F.year(F.from_utc_timestamp('period_start_utc','Asia/Ho_Chi_Minh')).isin(affected_years)
    # Only physical scalar/vector aggregates belong to this replacement scope.
    scope=scope & (F.col('unit')!='AQI')
    changes=reconcile(spark,table('metric_period'),frame(spark,'metric_period',output),KEYS['metric_period'],scope)
    return {'metric_aggregate_rows':len(output),'changes':changes}
