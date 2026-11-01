"""Independent six-pollutant oracle over actual pinned Silver and Gold snapshots."""
import json,math,sys,time
from pathlib import Path
from datetime import timedelta
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from app.repositories.gold.client import TrinoClient
from gold_numeric_oracle import dt,same,nowcast,round_index,CATEGORIES

OUT=Path('reports/gold/aqi_historical_optimization/v2_only')
NS='iceberg.gold_test_model_aqi_six_1day.'
POLLUTANTS=['pm25','pm10','co','no2','so2','o3']
BP={'pm25':[0,25,50,80,150,250,350,500],'pm10':[0,50,150,250,350,420,500,600],
    'co':[0,10000,30000,45000,60000,90000,120000,150000],
    'no2':[0,100,200,700,1200,2350,3100,3850],
    'so2':[0,125,350,550,800,1600,2100,2630],
    'o3':[0,160,200,300,400,800,1000,1200],'o3_8h':[0,100,120,170,210,400]}
INDICES=[0,50,100,150,200,300,400,500]


def interpolate(p,c):
    b=BP[p]
    if p=='o3_8h' and c>400:return None
    if c>=b[-1]:return float(INDICES[len(b)-1])
    for i in range(1,len(b)):
        if c<=b[i]:return INDICES[i-1]+(c-b[i-1])/(b[i]-b[i-1])*(INDICES[i]-INDICES[i-1])
    raise AssertionError((p,c))


def main():
    client=TrinoClient('http://127.0.0.1:8083',timeout=120);queries=[]
    def query(sql):
        begin=time.monotonic();rows=client.query(sql)
        queries.append(dict(sql=sql,seconds=time.monotonic()-begin,stats=client.last_stats))
        print('READ',len(rows),sql[:85],flush=True)
        return rows
    base=json.loads(Path('reports/gold/aqi_historical_optimization/one_day_live/selection.json').read_text())
    start,end,halo=map(dt,[base['start_utc'],base['end_utc'],base['halo_start_utc']])
    release=query('SELECT * FROM '+NS+"gold_release WHERE channel='model_aqi_1day'")
    assert len(release)==1
    release=release[0];rid=release['release_id'];snaps=json.loads(release['output_snapshots_json']);inputs=json.loads(release['input_snapshots_json'])
    def table(name):return NS+name+' FOR VERSION AS OF '+str(snaps[name])
    def gold(name):return query('SELECT * FROM '+table(name)+" WHERE release_id='"+rid+"'")
    series={r['series_id']:r['location_id'] for r in gold('dim_air_quality_series')}
    locations={r['location_id']:r['admin_code'] for r in gold('dim_location')}
    assert len(locations)==34
    weights=query('SELECT location_id,grid_point_id,area_fraction FROM '+table('bridge_cams_region_weight'))
    bylocation={loc:[(int(w['grid_point_id']),w['area_fraction']) for w in weights if w['location_id']==loc] for loc in locations}
    columns={'pm25':'pm2p5','pm10':'pm10','co':'co','no2':'no2','so2':'so2','o3':'o3'}
    sql='SELECT valid_time,'+','.join('CAST('+c+' AS ARRAY(DOUBLE)) '+p for p,c in columns.items())
    sql+=' FROM iceberg.silver.cams_cube_standard FOR VERSION AS OF '+str(inputs['nessie.silver.cams_cube_standard'])
    sql+=" WHERE dataset_id='"+base['dataset_id']+"' AND valid_time>=TIMESTAMP '"+halo.strftime('%Y-%m-%d %H:%M:%S')+" UTC' AND valid_time<=TIMESTAMP '"+end.strftime('%Y-%m-%d %H:%M:%S')+" UTC' ORDER BY valid_time"
    source=query(sql);assert len(source)==36
    concentration={}
    for row in source:
        h=dt(row['valid_time'])
        for loc,ws in bylocation.items():
            for p in POLLUTANTS:concentration[loc,h,p]=math.fsum(row[p][i]*w for i,w in ws)/math.fsum(w for i,w in ws)
    estimates={(loc,halo+i*timedelta(hours=1),p):(concentration[loc,halo+i*timedelta(hours=1),p]+concentration[loc,halo+(i+1)*timedelta(hours=1),p])/2 for loc in locations for i in range(35) for p in POLLUTANTS}
    original=gold('fact_air_quality_hourly');assert len(original)==4896
    for r in original:
        h=dt(r['hour_start_utc']);p=r['pollutant'];loc=series[r['series_id']]
        assert start<=h<end and r['temporal_support']=='instantaneous'
        same(r['value'],concentration[loc,h,p])
    derived=gold('fact_air_quality_hourly_estimated');assert len(derived)==4896
    for r in derived:
        h=dt(r['interval_start_utc']);loc=series[r['series_id']];p=r['pollutant']
        same(r['value'],estimates[loc,h,p]);assert dt(r['interval_end_utc'])==h+timedelta(hours=1)
        assert json.loads(r['metadata_json'])['input_snapshot_ids']==[inputs['nessie.silver.cams_cube_standard']]*2
    totals={};samples=[];domain_missing=0;dominant_counts={};increased={}
    for period in ['hourly','daily']:
        rows=gold('fact_model_aqi_'+period);assert len(rows)==(816 if period=='hourly' else 34)
        component_count=0;valid_gas_count=0;changed=0;seen=set()
        for r in rows:
            loc=series[r['series_id']];h=dt(r['hour_start_utc']) if period=='hourly' else start
            key=(loc,h);assert key not in seen;seen.add(key)
            expected={}
            if period=='hourly':
                for p in POLLUTANTS:
                    c=nowcast([estimates[loc,h-i*timedelta(hours=1),p] for i in range(12)]) if p in ('pm25','pm10') else estimates[loc,h,p]
                    expected[p,'nowcast12h' if p in ('pm25','pm10') else 'mean1h']=(c,interpolate(p,c),12 if p in ('pm25','pm10') else 1)
            else:
                assert str(r['aqi_date_local'])==base['local_day']
                for p in POLLUTANTS:
                    values=[estimates[loc,start+i*timedelta(hours=1),p] for i in range(24)]
                    c=math.fsum(values)/24 if p in ('pm25','pm10') else max(values)
                    expected[p,'mean24h' if p in ('pm25','pm10') else 'max1h']=(c,interpolate(p,c),24)
                rolling=[math.fsum(estimates[loc,start+(i-j)*timedelta(hours=1),'o3'] for j in range(8))/8 for i in range(24)]
                c=max(rolling);expected['o3','max8h']=(c,interpolate('o3_8h',c),24)
            meta=json.loads(r['metadata_json']);components=meta['components']
            assert set(meta['included_pollutants'])==set(POLLUTANTS) and meta['excluded_pollutants']==[]
            assert len(components)==len(expected)==(6 if period=='hourly' else 7)
            for c in components:
                k=(c['pollutant'],c['basis']);value,raw,count=expected[k]
                same(c['concentration'],value);assert c['input_count']==count
                if raw is None:
                    assert c['raw_index'] is None and c['missing_reason']=='o3_8h_above_domain';domain_missing+=1
                else:
                    same(c['raw_index'],raw);assert c['sub_index']==round_index(raw)
                    if c['pollutant'] not in ('pm25','pm10'):valid_gas_count+=1
                component_count+=1
            maximum=max(v[1] for v in expected.values() if v[1] is not None)
            overall=round_index(maximum);assert r['aqi']==overall and r['status']=='valid'
            dominant=sorted({p for (p,basis),value in expected.items() if value[1] is not None and math.isclose(value[1],maximum,rel_tol=0,abs_tol=1e-10)})
            assert meta['dominant_pollutants']==dominant
            category=next(c for upper,*c in CATEGORIES if overall<=upper);assert [r['category'],r['color']]==category
            assert r['method_version']=='cams-model-aqi-trapezoidal-v2' and r['applicability_profile']=='cams_model_six_pollutants_v2'
            assert dt(r['computable_after_utc'])==(h+timedelta(hours=1) if period=='hourly' else end)
            pm_only=round_index(max(v[1] for (p,b),v in expected.items() if p in ('pm25','pm10')))
            assert overall>=pm_only
            changed+=overall!=pm_only
            for p in dominant:dominant_counts[period+'/'+p]=dominant_counts.get(period+'/'+p,0)+1
            if locations[loc] in ('01','48','56') and (period=='daily' or h in (start,end-timedelta(hours=1))):
                samples.append(dict(period=period,admin_code=locations[loc],time=str(r.get('hour_start_utc',r.get('aqi_date_local'))),aqi=overall,pm_only_comparison=pm_only,dominant=dominant,components={p+'/'+b:raw for (p,b),(value,raw,count) in expected.items()}))
        totals[period]=dict(valid_overall=len(rows),components=component_count,valid_gas_components=valid_gas_count)
        increased[period]=changed
    for period in ['hourly','daily']:
        ref=gold('fact_aqi_'+period);assert all(r['aqi'] is None and r['method_version']=='vn-aqi-1459-2019-project-v1' for r in ref)
    baseline=json.loads(Path('reports/gold/aqi_historical_optimization/one_day_live/trino-evidence.json').read_text())['results']
    production=query('SELECT channel,release_id,output_snapshots_json FROM iceberg.gold.gold_current_release')
    assert sorted(production,key=lambda r:r['channel'])==sorted(baseline['production_pointers_before'],key=lambda r:r['channel'])
    native=query('SELECT channel,timeline_id FROM iceberg.gold.gold_timeline_current')
    assert native==baseline['production_timelines_before']
    result=dict(status='passed_real_data',release_id=rid,input_snapshots=inputs,output_snapshots=snaps,totals=totals,aqi_increases_vs_pm_only=increased,dominant_counts=dominant_counts,o3_8h_outside_domain=domain_missing,samples=samples,historical_records_not_modified=True,production_unchanged=True,queries=queries)
    (OUT/'verification.json').write_text(json.dumps(result,indent=2)+'\n')
    print('SIX_POLLUTANT_REAL_VERIFIED',json.dumps(totals),flush=True)

if __name__=='__main__':main()
