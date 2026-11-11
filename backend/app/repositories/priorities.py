"""Original Priority Areas DTO from pinned, materialized CAMS annual samples."""
from datetime import date,datetime
import math
from app.repositories.history import VN
from app.repositories.base import DataSourceUnavailable


def priorities(history,year=None):
    c=history.resolve()
    data=history.client.query("SELECT l.province_id,l.name,f.series_id,year(f.period_start_utc AT TIME ZONE 'Asia/Ho_Chi_Minh') year,f.value,f.unit,f.valid_samples,f.expected_samples FROM "+history.pinned(c,'fact_pollutant_measurement')+' f JOIN '+history.pinned(c,'series')+' s ON s.series_id=f.series_id JOIN '+history.pinned(c,'location')+" l ON s.location_id=l.location_id WHERE s.source_system='cams' AND f.metric='pm25' AND f.granularity='yearly' AND f.unit_verification_status='verified_source_contract'")
    years=sorted({r['year'] for r in data if r['year']<datetime.now(VN).year},reverse=True)
    if not years:raise DataSourceUnavailable('No completed CAMS year has published sample statistics')
    chosen=years[0] if year is None else year
    if chosen not in years:raise ValueError('Selected year has no completed published CAMS period')
    provinces=history.client.query('SELECT admin_code,max(admin_name) admin_name FROM '+history.pinned(c,'dim_admin_unit')+' GROUP BY admin_code')
    def annual(y):
        rows={}
        for r in data:
            if r['year']!=y:continue
            if r['province_id'] in rows:raise ValueError('Select one compatible CAMS series per province/year')
            reasons=[];valid=r['valid_samples'];expected=r['expected_samples']
            if r['unit'] not in ('ug/m3','µg/m³','μg/m³'):reasons.append('unsupported_contract')
            calendar_samples=(date(y+1,1,1)-date(y,1,1)).days*24
            if expected!=calendar_samples or not 0<=valid<=expected:reasons.append('invalid_sample_support')
            if valid!=expected:reasons.append('incomplete_samples')
            if r['value'] is None or not math.isfinite(r['value']) or r['value']<0:reasons.append('no_data')
            eligible=not reasons
            rows[r['province_id']]=dict(province_code=r['province_id'],province_name=r['name'],year=y,annual_pm25=r['value'],unit='µg/m³',rank=None,who_level=who_level(r['value']) if eligible else None,valid_samples=valid,expected_samples=expected,missing_samples=max(0,expected-valid),coverage=valid/expected if expected else None,eligible=eligible,reasons=reasons,source='CAMS',cadence_minutes=60,series_id=r['series_id'])
        for province in provinces:
            code=province['admin_code']
            if code not in rows:
                expected=(date(y+1,1,1)-date(y,1,1)).days*24
                rows[code]=dict(province_code=code,province_name=province['admin_name'],year=y,annual_pm25=None,unit='µg/m³',rank=None,who_level=None,valid_samples=0,expected_samples=expected,missing_samples=expected,coverage=0.,eligible=False,reasons=['no_data'],source='CAMS',cadence_minutes=60,series_id=None)
        ranked=sorted((r for r in rows.values() if r['eligible']),key=lambda r:(-r['annual_pm25'],r['province_code']))
        for i,r in enumerate(ranked):r['rank']=ranked[i-1]['rank'] if i and ranked[i-1]['annual_pm25']==r['annual_pm25'] else i+1
        return rows
    rows=annual(chosen);previous=annual(chosen-1)
    for code,r in rows.items():
        old=previous.get(code);baseline=old['annual_pm25'] if old and old['eligible'] and r['eligible'] else None
        delta=r['annual_pm25']-baseline if baseline is not None else None
        r.update(previous_year_pm25=baseline,delta=delta,delta_percent=delta/baseline*100 if delta is not None and baseline else None)
    return dict(year=chosen,years=years,rows=list(rows.values()),source='CAMS',timeline_id=c['publication_id'],compatibility_id='cams',release_ids=[c['publication_id']],missing_scopes=[],aggregation_method='Valid native CAMS samples, Vietnamese calendar year; Gold annual sum/count.',quality_policy='Rank only complete verified hourly source support; partial years remain explicitly unranked.',limitations='Model area estimates and instantaneous samples; WHO comparison is analytical, not measured legal compliance.')


def who_level(value):
    for bound, label in ((5, 'AQG'), (10, 'IT-4'), (15, 'IT-3'), (25, 'IT-2'), (35, 'IT-1')):
        if value <= bound:
            return label
    return 'above-IT-1'
