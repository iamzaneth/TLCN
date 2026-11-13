"""Run the restored Silver transforms against verified Bronze archives.

The adapter mirrors verified immutable objects into a batch-shaped Bronze path
so legacy jobs retain their source-file lineage contract. No source object or
existing Bronze batch is overwritten.
"""
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
import re
import sys
from uuid import uuid4
from urllib.parse import urlsplit
from core import identity

SILVER_DIR = Path(__file__).resolve().parent.parent / 'silver'


class MirrorMismatch(ValueError):
    """An existing immutable batch object is incomplete or inconsistent."""


def _safe_relative(value):
    path = PurePosixPath(value)
    if not value or path.is_absolute() or '..' in path.parts or path.as_posix() != value or '\\' in value:
        raise ValueError('Invalid legacy Bronze relative path')
    return value


def _copy_verified(spark, source_uri, target_uri, sha256, size):
    """Copy once via Hadoop and validate both immutable objects on every run."""
    from bronze import remote_sha256
    jvm = spark._jvm
    source = jvm.org.apache.hadoop.fs.Path(source_uri)
    target = jvm.org.apache.hadoop.fs.Path(target_uri)
    conf = spark.sparkContext._jsc.hadoopConfiguration()
    fs = source.getFileSystem(conf); target_fs = target.getFileSystem(conf)
    if remote_sha256(spark, fs, source) != sha256 or fs.getFileStatus(source).getLen() != size:
        raise ValueError('Legacy Bronze source integrity failure')
    if not target_fs.exists(target):
        if not jvm.org.apache.hadoop.fs.FileUtil.copy(fs, source, target_fs, target, False, False, conf):
            raise ValueError('Legacy Bronze mirror copy failed')
    try:
        matches = remote_sha256(spark, target_fs, target) == sha256 and target_fs.getFileStatus(target).getLen() == size
    except Exception as exc:
        raise MirrorMismatch('Legacy Bronze mirror cannot be verified') from exc
    if not matches:
        raise MirrorMismatch('Legacy Bronze mirror integrity failure')
    return str(target)


def mirror(spark, dataset, batch_id, files, force_fresh=False):
    """Create immutable batch-shaped copies and return legacy metadata rows."""
    if not re.fullmatch(r'[0-9a-f]{64}', batch_id):
        raise ValueError('Invalid legacy Bronze batch identity')
    parts = dataset.lower().split('/')
    if len(parts) != 2 or any(not re.fullmatch(r'[a-z0-9_-]+', p) for p in parts):
        raise ValueError('Invalid legacy dataset')
    if not files:
        raise ValueError('Legacy Bronze inventory is empty')
    base = 's3a://lakehouse/bronze/legacy/' + '/'.join(parts) + '/batch_id=' + batch_id
    seen = set()
    for record in files:
        name = _safe_relative(record['relative_file'])
        if name in seen or not re.fullmatch(r'[0-9a-f]{64}', record['sha256']) or record['bytes'] < 0:
            raise ValueError('Invalid or duplicate legacy Bronze object')
        seen.add(name)
        uri = urlsplit(record['uri'])
        if (uri.scheme != 's3a' or uri.netloc != 'lakehouse' or not uri.path.startswith('/bronze/')
                or uri.query or uri.fragment):
            raise ValueError('Legacy Bronze source is not an archived object')
        _safe_relative(uri.path[1:])
    # Never overwrite or delete a partial mirror. A failed transfer can leave
    # an object at the stable path; retry into a fresh retained attempt prefix.
    for attempt in range(2):
        attempt_base = base if attempt == 0 and not force_fresh else base + '/attempt=' + uuid4().hex
        metadata = []
        try:
            for record in files:
                name = record['relative_file']
                target = _copy_verified(spark, record['uri'], attempt_base + '/files/' + name, record['sha256'], record['bytes'])
                metadata.append((name, name.rsplit('.', 1)[-1].lower(), record['bytes'], record['sha256'], target))
            return attempt_base, metadata
        except MirrorMismatch:
            if attempt: raise
    raise AssertionError('Unreachable mirror retry')


def ensure_batch(spark, common, base, dataset, batch_id, files, metadata):
    """Create or verify immutable legacy Bronze sidecars and load the batch."""
    from pyspark.sql import types as T
    expected_fingerprint = identity(sorted((r['relative_file'], r['sha256'], r['bytes']) for r in files))
    path = spark._jvm.org.apache.hadoop.fs.Path(base)
    fs = path.getFileSystem(spark.sparkContext._jsc.hadoopConfiguration())
    metadata_path = base + '/_file_metadata'; manifest_path = base + '/_ingestion_manifest'
    def exists(value): return fs.exists(spark._jvm.org.apache.hadoop.fs.Path(value))
    meta_done = exists(metadata_path + '/_SUCCESS'); manifest_done = exists(manifest_path + '/_SUCCESS')
    if not meta_done or not manifest_done:
        if exists(metadata_path) or exists(manifest_path):
            raise MirrorMismatch('Incomplete immutable legacy Bronze sidecars')
        now = datetime.now(timezone.utc); source, name = dataset.lower().split('/')
        schema = T.StructType([
            T.StructField('source_file', T.StringType(), False), T.StructField('relative_file', T.StringType(), False),
            T.StructField('source', T.StringType(), False), T.StructField('dataset', T.StringType(), False),
            T.StructField('file_format', T.StringType(), False), T.StructField('file_size', T.LongType(), False),
            T.StructField('file_sha256', T.StringType(), False), T.StructField('modification_time', T.TimestampType(), True),
            T.StructField('ingestion_timestamp', T.TimestampType(), False), T.StructField('ingestion_date', T.DateType(), False),
            T.StructField('batch_id', T.StringType(), False), T.StructField('bronze_object', T.StringType(), False)])
        values=[(dataset+'/'+rel,rel,source,name,fmt,size,sha,None,now,now.date(),batch_id,uri)
                for rel,fmt,size,sha,uri in metadata]
        spark.createDataFrame(values,schema).write.mode('errorifexists').parquet(metadata_path)
        manifest_schema=T.StructType([
            T.StructField('schema_version',T.IntegerType(),False),T.StructField('source',T.StringType(),False),
            T.StructField('dataset',T.StringType(),False),T.StructField('batch_id',T.StringType(),False),
            T.StructField('ingestion_date',T.StringType(),False),T.StructField('ingestion_timestamp',T.StringType(),False),
            T.StructField('file_count',T.LongType(),False),T.StructField('total_bytes',T.LongType(),False),
            T.StructField('input_fingerprint',T.StringType(),False),T.StructField('landing_root',T.StringType(),True),
            T.StructField('bronze_path',T.StringType(),False)])
        manifest=[(1,source,name,batch_id,now.date().isoformat(),now.isoformat(),len(files),
                   sum(r['bytes'] for r in files),expected_fingerprint,None,base)]
        spark.createDataFrame(manifest,manifest_schema).coalesce(1).write.mode('errorifexists').json(manifest_path)
    try:
        batch=common.load_bronze_batch(spark,base)
    except Exception as exc:
        raise MirrorMismatch('Legacy Bronze sidecars cannot be verified') from exc
    validate_loaded_batch(common, batch, dataset, batch_id, files, metadata)
    return batch


def validate_loaded_batch(common, batch, dataset, batch_id, files, metadata):
    """Verify sidecar identity as well as its complete per-file inventory."""
    expected_fingerprint = identity(sorted((r['relative_file'], r['sha256'], r['bytes']) for r in files))
    loaded = common.metadata_rows(batch)
    actual={(r.source_file,r.file_format,r.file_sha256,r.file_size,r.bronze_object) for r in loaded}
    expected={(rel,fmt,sha,size,uri) for rel,fmt,size,sha,uri in metadata}
    source, name = dataset.lower().split('/')
    if (batch.input_fingerprint!=expected_fingerprint or batch.batch_id!=batch_id or actual!=expected
            or batch.source!=source or batch.dataset_name!=name or batch.file_count!=len(files)
            or len(loaded)!=len(files) or len(metadata)!=len(files)):
        raise MirrorMismatch('Legacy Bronze sidecar inventory changed')


def ingest(spark, dataset, batch_id, files, cams_start=None, cams_end=None):
    """Run the legacy Silver job in the current Spark session."""
    if str(SILVER_DIR) not in sys.path:
        sys.path.insert(0, str(SILVER_DIR))
    import common
    import importlib
    modules = {'waqi/historical': 'waqi_bronze_to_silver',
               'climate_trace/climate_trace_vietnam': 'climate_trace_bronze_to_silver',
               'reference/vietnamese-provinces-database': 'admin_bronze_to_silver',
               'reference/vietnam_administrative_divisions': 'admin_bronze_to_silver',
               'CAMS/EAC4': 'cams_bronze_to_silver'}
    if dataset not in modules:
        raise ValueError('Unsupported legacy Silver dataset')
    job = importlib.import_module(modules[dataset])
    for module in sorted(SILVER_DIR.glob('*.py')):
        spark.sparkContext.addPyFile(str(module))
    old_timezone = spark.conf.get('spark.sql.session.timeZone')
    run = None
    try:
        spark.conf.set('spark.sql.session.timeZone', common.SILVER_TIMEZONE)
        common.bootstrap_schema(spark, str(SILVER_DIR / 'legacy_silver.sql'))
        base, metadata = mirror(spark, dataset, batch_id, files)
        try:
            batch=ensure_batch(spark,common,base,dataset,batch_id,files,metadata)
        except MirrorMismatch:
            base,metadata=mirror(spark,dataset,batch_id,files,force_fresh=True)
            batch=ensure_batch(spark,common,base,dataset,batch_id,files,metadata)
        version = None
        if dataset.startswith('reference/'):
            version, snap_date, uri, license_name, preferred = job.source_contract(spark, batch, None)
            dataset_id = common.register_dataset(spark, batch, source_version=version, source_uri=uri, license_name=license_name)
        else:
            version = 'EAC4-hourly-v1' if dataset == 'CAMS/EAC4' else None
            dataset_id = common.register_dataset(spark, batch, source_version=version)
        if dataset == 'CAMS/EAC4': job.ensure_cube_schema(spark)
        if dataset.startswith('climate_trace/'): job.migrate_emission_position_schema(spark)
        run = common.start_run(spark, batch, dataset_id, job.PIPELINE,
                               pipeline_version=getattr(job, 'PIPELINE_VERSION', common.PIPELINE_VERSION))
        if not run.skipped:
            if dataset.startswith('reference/'):
                counts = job.transform(spark, batch, run, dataset_id, version, snap_date, preferred)
            elif dataset == 'CAMS/EAC4' and cams_start is not None:
                from aqi.engine import local_day_bounds, HOUR
                lo=local_day_bounds(cams_start)[0]-11*HOUR
                hi=local_day_bounds(cams_end)[0]
                counts=job.transform(spark,batch,run,start_utc=lo,end_utc=hi)
            else:
                counts = job.transform(spark, batch, run)
            common.finish_run(spark, run, status='succeeded', input_rows=counts[0], output_rows=counts[1], duplicate_rows=counts[2])
        return {'dataset_id': dataset_id, 'run_id': run.run_id, 'bronze_path': base}
    except Exception as exc:
        if run is not None and not run.skipped:
            common.finish_run(spark, run, status='failed', error_message=str(exc))
        raise
    finally:
        spark.conf.set('spark.sql.session.timeZone', old_timezone)
