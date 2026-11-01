"""Read-only discovery and independent Trino acceptance for one real Gold day."""
import argparse,json,sys,time,urllib.request
from pathlib import Path
from datetime import datetime,timedelta,timezone
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from app.repositories.gold.client import TrinoClient
OUT=Path('reports/gold/aqi_historical_optimization/v2_only')
VN=timezone(timedelta(hours=7))

class Evidence:
    def __init__(self):
        self.client=TrinoClient('http://127.0.0.1:8083',timeout=120);self.data={};self.queries=[]
        saved=OUT/'trino-evidence.json'
        if saved.exists():
            prior=json.loads(saved.read_text());self.data=prior['results'];self.queries=prior['queries']
    def query(self,name,sql,retain=True):
        begin=time.monotonic()
        rows=self.client.query(sql)
        self.queries.append(dict(name=name,sql=sql,seconds=time.monotonic()-begin,stats=self.client.last_stats))
        self.data[name]=rows if retain else dict(row_count=len(rows),sample=rows[:2])
        self.save()
        print(name+': '+json.dumps(rows if retain else dict(row_count=len(rows)),default=str)[:3500],flush=True)
        return rows
    def save(self):
        OUT.mkdir(parents=True,exist_ok=True)
        (OUT/'trino-evidence.json').write_text(json.dumps(dict(results=self.data,queries=self.queries),indent=2,default=str)+'\n')

def discover(e):
    for name,url in [('trino','http://127.0.0.1:8083/v1/info'),('minio','http://127.0.0.1:9000/minio/health/live'),('nessie','http://127.0.0.1:19120/api/v2/config')]:
        with urllib.request.urlopen(url,timeout=10) as r:e.data[name]=dict(status=r.status,body=r.read().decode()[:3000])
    e.query('datasets',"SELECT dataset_id,source_system,source_version FROM iceberg.silver.dataset WHERE source_system='cams'")
    e.query('cube_refs','SELECT * FROM iceberg.silver."cams_cube_standard$refs"')
    e.query('cube_range','SELECT dataset_id,count(*) rows,min(valid_time) first_time,max(valid_time) last_time FROM iceberg.silver.cams_cube_standard GROUP BY dataset_id')
    e.query('source_registry','SELECT dataset_id,column_name,standard_unit,quality_status,conversion_metadata FROM iceberg.silver.cams_cube_standard_source')
    e.query('production_pointers_before',"SELECT channel,release_id,output_snapshots_json FROM iceberg.gold.gold_current_release")
    e.query('production_timelines_before',"SELECT channel,timeline_id FROM iceberg.gold.gold_timeline_current")
    e.save()

def select(e):
    ds=[r for r in e.data['datasets'] if r['source_version']=='EAC4-hourly-v1']
    assert len(ds)==1
    dataset=ds[0]['dataset_id']
    span=next(r for r in e.data['cube_range'] if r['dataset_id']==dataset)
    day=(datetime.fromisoformat(span['first_time'].replace('Z','+00:00')).astimezone(VN)+timedelta(days=2)).date()
    start=datetime.combine(day,datetime.min.time(),VN).astimezone(timezone.utc);end=start+timedelta(days=1)
    halo=start-timedelta(hours=11)
    snapshots={}
    for table in ['dataset','cams_cube_standard','cams_cube_standard_source','cams_grid','cams_grid_point','ingestion_run','admin_unit','admin_boundary']:
        snapshots[table]=e.query('silver_snapshot_'+table,'SELECT snapshot_id FROM iceberg.silver."'+table+'$refs" WHERE name=\'main\'')[0]['snapshot_id']
    registry=[r for r in e.data['source_registry'] if r['dataset_id']==dataset]
    assert len({r['column_name'] for r in registry})==20
    assert all(r['quality_status']=='validated' and json.loads(r['conversion_metadata'])['source_time']['stepType']=='instant' for r in registry)
    predicate="dataset_id='"+dataset+"' AND valid_time>=TIMESTAMP '"+halo.strftime('%Y-%m-%d %H:%M:%S')+" UTC' AND valid_time<=TIMESTAMP '"+end.strftime('%Y-%m-%d %H:%M:%S')+" UTC'"
    source='iceberg.silver.cams_cube_standard FOR VERSION AS OF '+str(snapshots['cams_cube_standard'])
    timestamps=e.query('input_timestamps','SELECT valid_time,grid_id,ingestion_run_id FROM '+source+' WHERE '+predicate+' ORDER BY valid_time')
    assert len(timestamps)==36
    assert [datetime.fromisoformat(r['valid_time'].replace('Z','+00:00')) for r in timestamps]==[halo+timedelta(hours=i) for i in range(36)]
    summaries=[]
    for r in registry:
        metric=r['column_name'];nonnegative=metric not in ('t2m','d2m','t_model','u10','v10')
        valid='x IS NOT NULL AND is_finite(x)'+(' AND x>=0' if nonnegative else '')
        rows=e.query('input_metric_'+metric,'SELECT count(*) hours,min(cardinality('+metric+')) min_cells,max(cardinality('+metric+')) max_cells,count_if(all_match('+metric+',x -> '+valid+')) valid_arrays FROM '+source+' WHERE '+predicate)
        assert rows[0]['hours']==36 and rows[0]['valid_arrays']==36
        summaries.append(dict(r,**rows[0]))
    e.query('grids','SELECT * FROM iceberg.silver.cams_grid')
    selection=dict(dataset_id=dataset,source_version=ds[0]['source_version'],local_day=str(day),start_utc=start.isoformat(),end_utc=end.isoformat(),halo_start_utc=halo.isoformat(),snapshots=snapshots,input_timestamps=timestamps,metrics=summaries)
    (OUT/'selection.json').write_text(json.dumps(selection,indent=2)+'\n')
    print('SELECTED '+str(day),flush=True)

def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['discover','select','verify','serving']);a=p.parse_args()
    e=Evidence()
    if a.action=='verify':
        from one_day_gold_verify import verify
        verify(e)
    elif a.action=='serving':
        from one_day_gold_verify import verify_serving
        verify_serving(e)
    else:(discover if a.action=='discover' else select)(e)
if __name__=='__main__':main()
