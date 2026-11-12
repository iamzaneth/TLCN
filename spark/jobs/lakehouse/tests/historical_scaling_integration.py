"""Real CAMS seven-day/month/chunk interruption acceptance in empty namespaces.

State is an append-only test checkpoint outside canonical publication tables.
Run --phase reference, then --phase chunks --interrupt-after 1, then resume
--phase chunks with the same --state. Completed chunk snapshots are verified.
"""
from pathlib import Path
import argparse,json,sys,time,resource,os
from datetime import date,timedelta
sys.path.insert(0,str(Path(__file__).resolve().parent))
from acceptance_support import create_namespace,select,activate
import core

START=date(2004,2,1);END=date(2004,3,1)


def save(path,state):
    temporary=path.with_suffix('.partial');temporary.write_text(core.encoded(state)+'\n');temporary.replace(path)


def metrics(spark,tables):
    result={}
    for name in core.SILVER+core.GOLD:
        q=tables[name]
        files=spark.table(q+'.files').selectExpr('count(*) n','coalesce(sum(file_size_in_bytes),0) bytes','coalesce(min(file_size_in_bytes),0) minimum','coalesce(max(file_size_in_bytes),0) maximum').first().asDict()
        files['snapshots']=spark.table(q+'.snapshots').count()
        files['manifests']=spark.table(q+'.manifests').count()
        result[name]=files
    return result


def process(spark,root,start,end,policies,label,stage=False):
    import cams,analytics
    started=time.monotonic();spark._lakehouse_input_files=[]
    result=cams.ingest(spark,root,core.identity('real-cams-acceptance',start,end),start,end)
    ingest_seconds=time.monotonic()-started
    core.upsert(spark,'input_file',list({r['file_id']:r for r in spark._lakehouse_input_files}.values()));spark._lakehouse_input_files=None
    compute_start=time.monotonic();result.update(cams.compute(spark,start,end,policies))
    compute_seconds=time.monotonic()-compute_start
    analytics.aggregate(spark,policies['period']);analytics.metric_aggregates(spark)
    if stage:
        from dimensional import materialize
        from run import validate
        materialize(spark)
        published=core.publication(spark,{'fixture':label},policies,validate(spark),activate=False)
    else:published=activate(spark,policies,label)
    hours=spark.table(core.table('aqi_hourly')).where("hour_start_utc>=TIMESTAMP '"+str(start-timedelta(days=1))+" 17:00:00' AND hour_start_utc<TIMESTAMP '"+str(end-timedelta(days=1))+" 17:00:00'")
    assert hours.count()==34*24*(end-start).days
    assert hours.select('series_id','hour_start_utc').distinct().count()==hours.count()
    assert spark.table(core.table('aqi_daily')).where("local_date>=DATE '"+str(start)+"' AND local_date<DATE '"+str(end)+"'").count()==34*(end-start).days
    return dict(start=str(start),end=str(end),wall_seconds=time.monotonic()-started,
        ingest_seconds=ingest_seconds,compute_seconds=compute_seconds,
        python_peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        python_cpu_seconds=resource.getrusage(resource.RUSAGE_SELF).ru_utime,
        result=result,publication_id=published['publication_id'],pins=json.loads(published['snapshots_json']))


def main():
    p=argparse.ArgumentParser();p.add_argument('--phase',choices=['reference','chunks'],required=True)
    p.add_argument('--state',type=Path,required=True);p.add_argument('--interrupt-after',type=int)
    p.add_argument('--landing',type=Path,default=Path('/opt/spark/work-dir/landing'));args=p.parse_args()
    spark=core.spark_session();policies=json.loads((core.HERE/'policies.json').read_text());started=time.monotonic()
    try:
        import sources,analytics
        if args.phase=='reference':
            if args.state.exists():raise ValueError('Reference checkpoint already exists; retain it and choose a new state path')
            ns,tables=create_namespace(spark,'scaling_full');select(tables)
            spark._lakehouse_input_files=[];sources.geography(spark,args.landing,'real-geography-reference')
            core.upsert(spark,'input_file',list({r['file_id']:r for r in spark._lakehouse_input_files}.values()));spark._lakehouse_input_files=None
            state=dict(reference_namespace=ns,reference_tables=tables,policy_sha256=core.identity(policies),source_root=str(args.landing),
                executable_hashes={str(f.relative_to(core.HERE.parent)):core.checksum(f) for f in core.definition_files()},completed_chunks=[])
            state['seven_day']=process(spark,args.landing,START,START+timedelta(days=7),policies,'seven-day-real-reference')
            save(args.state,state);print('AQ_SCALING_CHECKPOINT '+core.encoded({'phase':'seven_day','metrics':state['seven_day']}),flush=True)
            state['month']=process(spark,args.landing,START,END,policies,'calendar-month-real-reference')
            state['reference_storage']=metrics(spark,tables);state['reference_wall_seconds']=time.monotonic()-started
            state['reference_complete']=True;save(args.state,state)
        else:
            state=json.loads(args.state.read_text())
            if not state.get('reference_complete'):raise ValueError('Reference phase incomplete')
            now={str(f.relative_to(core.HERE.parent)):core.checksum(f) for f in core.definition_files()}
            changes={n:dict(previous=h,current=now.get(n)) for n,h in state['executable_hashes'].items() if now.get(n)!=h}
            # Provider correction code is never imported/executed by this
            # geography/CAMS fixture. Record its separate concurrent review;
            # every executed scientific/storage definition must remain exact.
            unused={'provider.py','quality.py'}
            if state['policy_sha256']!=core.identity(policies) or set(changes)-unused or set(now)!=set(state['executable_hashes']):raise ValueError('Checkpoint executed definitions/policies changed; no silent resume')
            state['unexecuted_provider_definition_changes']=changes
            if 'chunk_tables' not in state:
                ns,tables=create_namespace(spark,'scaling_chunks');state.update(chunk_namespace=ns,chunk_tables=tables);select(tables)
                spark._lakehouse_input_files=[];sources.geography(spark,args.landing,'real-geography-reference')
                core.upsert(spark,'input_file',list({r['file_id']:r for r in spark._lakehouse_input_files}.values()));spark._lakehouse_input_files=None
                save(args.state,state)
            else:select(state['chunk_tables'])
            # Completed chunks are independently pinned and must still be readable.
            for chunk in state['completed_chunks']:
                for q,pin in chunk['pins'].items():spark.read.option('snapshot-id',str(pin)).table(q).limit(1).collect()
            if state['completed_chunks']:
                core.recover(spark,{'snapshots_json':core.encoded(state['completed_chunks'][-1]['pins'])})
            state['resumed_completed_chunks']=len(state['completed_chunks'])
            chunks=[];day=START
            while day<END:
                stop=min(END,day+timedelta(days=7));chunks.append((day,stop));day=stop
            for index,(lo,hi) in enumerate(chunks):
                if index<len(state['completed_chunks']):continue
                result=process(spark,args.landing,lo,hi,policies,'calendar-month-chunk-'+str(index),stage=True)
                state['completed_chunks'].append(result);save(args.state,state)
                print('AQ_SCALING_CHECKPOINT '+core.encoded({'phase':'chunk','index':index,'metrics':result}),flush=True)
                if args.interrupt_after and len(state['completed_chunks'])==args.interrupt_after:
                    state['controlled_interruption']=dict(after_completed_chunks=len(state['completed_chunks']),incomplete_chunks=len(chunks)-len(state['completed_chunks']),exit_code=75)
                    assert core.current(spark) is None,'Incomplete plan became visible'
                    # Begin the next chunk, then lose its uncommitted Silver
                    # work. Resume must restore the completed staged snapshots
                    # and retry this incomplete chunk from original GRIB.
                    if index+1<len(chunks):
                        import cams
                        next_lo,next_hi=chunks[index+1]
                        spark._lakehouse_input_files=[]
                        cams.ingest(spark,args.landing,'interrupted-incomplete-chunk',next_lo,next_hi)
                        spark._lakehouse_input_files=None
                        state['controlled_interruption']['incomplete_silver_written']=True
                    save(args.state,state);raise SystemExit(75)
            # Compare actual dimensional values/keys/units/QC/coverage both ways.
            # Source slice IDs differ with chunk boundaries; lineage is checked
            # separately via the immutable original-message inventory.
            differences={}
            from pyspark.sql import functions as F
            aliases={}
            for tables in (state['reference_tables'],state['chunk_tables']):
                for r in spark.table(tables['input_file']).collect():
                    metadata=json.loads(r.metadata_json)
                    if metadata.get('original_archive'):aliases[r.file_id]=Path(metadata['original_archive']).name
            def normalize_lineage(text):
                def norm(value):
                    if isinstance(value,str):return aliases.get(value,value)
                    if isinstance(value,list):return [norm(v) for v in value]
                    if isinstance(value,dict):return {k:norm(v) for k,v in value.items()}
                    return value
                return json.dumps(norm(json.loads(text)),sort_keys=True,separators=(',',':'),default=str)
            normalize=F.udf(normalize_lineage,'string')
            def grid_capture(text):
                value=json.loads(text)
                # This generic descriptor captures the first GRIB header seen
                # by an ingestion task. Its sample-message clock is operational;
                # every actual valid/reference clock is compared in cams_cube's
                # per-message conversion metadata, and all grid geometry stays exact.
                for key in ('validityDate','validityTime','dataDate','dataTime'):value.pop(key,None)
                return json.dumps(value,sort_keys=True,separators=(',',':'))
            normalize_grid=F.udf(grid_capture,'string')
            for name in core.GOLD+('cams_cube','cams_grid','series','geography','spatial_weight'):
                left=spark.table(state['reference_tables'][name]);right=spark.table(state['chunk_tables'][name])
                if 'lineage_json' in left.columns:
                    left=left.withColumn('lineage_json',normalize('lineage_json'));right=right.withColumn('lineage_json',normalize('lineage_json'))
                if name=='cams_grid':
                    left=left.withColumn('metadata_json',normalize_grid('metadata_json'));right=right.withColumn('metadata_json',normalize_grid('metadata_json'))
                if name=='cams_cube':
                    left=left.drop('source_file_id','batch_id');right=right.drop('source_file_id','batch_id')
                columns=left.columns
                missing=left.select(*columns).exceptAll(right.select(*columns)).count();extra=right.select(*columns).exceptAll(left.select(*columns)).count()
                differences[name]=dict(missing=missing,extra=extra)
                if missing or extra:raise AssertionError((name,missing,extra))
            final_publication=activate(spark,policies,'completed-calendar-month-plan')
            state['final_publication_id']=final_publication['publication_id']
            state.update(differences=differences,chunk_storage=metrics(spark,state['chunk_tables']),chunks_complete=True,
                recovery_verified=bool(state.get('controlled_interruption') and state['resumed_completed_chunks']>0),
                lineage_validation='Compared recursively normalized Bronze slice references by original archive name, exact logical times, all normalized cube values/conversion metadata, and stable per-endpoint model message IDs; no numeric tolerance applied',
                excluded_operational_metadata={'cams_grid.metadata_json':['validityDate','validityTime','dataDate','dataTime']},
                memory_measurement='Python process ru_maxrss is measured; JVM/executor peak requires container/JVM telemetry',
                final_wall_seconds=time.monotonic()-started)
            save(args.state,state)
        print('AQ_SCALING '+core.encoded(state),flush=True)
    finally:spark.stop()

if __name__=='__main__':main()
