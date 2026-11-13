"""Two native CAMS messages per field, isolated local Iceberg, no production writes."""
import hashlib, re, tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
import eccodes as ec
from pyspark.sql import SparkSession
import legacy_ingest
from legacy_local_fixture import batch as local_batch
legacy_ingest.ensure_batch = local_batch
from legacy_snapshots import CAMS_TABLES, capture
from legacy_cams import prepare_pinned, materialize_pinned

with tempfile.TemporaryDirectory(prefix='legacy-cams-e2e-') as tmp:
    root=Path(tmp); batch_dir=root/'files'; batch_dir.mkdir()
    sources=sorted(Path('/opt/spark/work-dir/landing/CAMS/EAC4').glob('*/2003.grib'))
    if len(sources)!=20: raise ValueError('Expected 20 native CAMS GRIB files')
    files=[]; metadata=[]; verified={}
    for source in sources:
        target=batch_dir/(source.parent.name+'.grib')
        with source.open('rb') as src, target.open('wb') as dst:
            for _ in range(2):
                message=ec.codes_grib_new_from_file(src)
                if message is None: raise ValueError('Missing test GRIB message')
                try: dst.write(ec.codes_get_message(message))
                finally: ec.codes_release(message)
        sha=hashlib.sha256(target.read_bytes()).hexdigest(); size=target.stat().st_size
        files.append(dict(relative_file=target.name,uri='s3a://lakehouse/bronze/test',sha256=sha,bytes=size))
        metadata.append((target.name,'grib',size,sha,target.as_uri()))
        verified[target.name,sha]='file-'+target.name
    spark=(SparkSession.builder.master('local[1]').appName('legacy-cams-e2e')
        .config('spark.sql.catalog.nessie','org.apache.iceberg.spark.SparkCatalog')
        .config('spark.sql.catalog.nessie.type','hadoop').config('spark.sql.catalog.nessie.warehouse',str(root/'warehouse'))
        .config('spark.sql.shuffle.partitions','2').getOrCreate())
    spark.sparkContext.setLogLevel('ERROR')
    try:
        spark.conf.unset('spark.sql.catalog.nessie.catalog-impl'); spark.conf.unset('spark.sql.catalog.nessie.io-impl')
        legacy_ingest.mirror=lambda spark,dataset,batch,files: (root.as_uri(),metadata)
        result=legacy_ingest.ingest(spark,'CAMS/EAC4','d'*64,files)
        manifest=capture(spark,CAMS_TABLES)
        cube=spark.table('nessie.silver.cams_cube_standard').orderBy('valid_time').collect()
        assert len(cube)==2
        start=cube[0].valid_time.replace(tzinfo=timezone.utc)
        grids,rows=prepare_pinned(spark,manifest,result['dataset_id'],start,start+timedelta(hours=1),verified,{'d'*64})
        assert len(grids)==1 and len(rows)==40
        for row in rows:
            old=next(c for c in cube if c.valid_time==row['valid_time_utc'])
            assert row['values']==old[row['metric']]
        ddl=re.sub(r"LOCATION\s+'s3a://[^']+'",'',Path('/opt/spark/work-dir/jobs/lakehouse/schema.sql').read_text())
        for statement in ddl.split(';'):
            if 'CREATE NAMESPACE' in statement or any('nessie.aq_silver.'+name+' (' in statement for name in ('cams_grid','cams_cube')):
                spark.sql(statement)
        stage=materialize_pinned(spark,manifest,result['dataset_id'],start,start+timedelta(hours=1),verified,{'d'*64})
        assert stage['cube_rows']==40 and spark.table('nessie.aq_silver.cams_cube').count()==40
        # Simulate an older loaded archive without message-level metadata. Do
        # not fabricate metadata from the cube: a new verified ingestion batch
        # must reconstruct it from the retained GRIB bytes.
        spark.sql('DELETE FROM nessie.silver.cams_message_metadata')
        missing=capture(spark,CAMS_TABLES)
        try:prepare_pinned(spark,missing,result['dataset_id'],start,start+timedelta(hours=1),verified)
        except ValueError as exc:assert 'metadata' in str(exc)
        else:raise AssertionError('Legacy metadata gap accepted')
        repaired=legacy_ingest.ingest(spark,'CAMS/EAC4','e'*64,files)
        migrated=capture(spark,CAMS_TABLES)
        _,replayed=prepare_pinned(spark,migrated,repaired['dataset_id'],start,start+timedelta(hours=1),verified)
        assert len(replayed)==40
        assert all(row['batch_id']=='e'*64 for row in replayed)
        print('LEGACY_CAMS_END_TO_END_PASSED',flush=True)
    finally:
        spark.stop()
