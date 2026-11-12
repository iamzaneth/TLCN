"""Bridge restored Silver jobs to the current coordinated Gold build."""
from datetime import timedelta
from pathlib import PurePosixPath
from core import snapshot, table
from legacy_snapshots import (WAQI_TABLES, EMISSION_TABLES, GEOGRAPHY_TABLES,
                              CAMS_TABLES, bind_build, capture, read)

DATASETS = {'waqi': 'waqi/historical', 'emissions': 'climate_trace/climate_trace_vietnam',
            'reference_admin': 'reference/vietnam_administrative_divisions',
            'geography': 'reference/vietnamese-provinces-database', 'cams': 'CAMS/EAC4'}
INVENTORIES = {'waqi': WAQI_TABLES, 'emissions': EMISSION_TABLES,
               'geography': GEOGRAPHY_TABLES, 'cams': CAMS_TABLES}


def frozen_manifest(spark,contract,kind,result,batch):
    """Replay a source's original pins even if another source moved run heads."""
    previous=contract.get('legacy_'+kind+'_snapshots')
    if previous is not None:
        from pyspark.sql import functions as F
        runs=read(spark,previous,'nessie.silver.ingestion_run',INVENTORIES[kind]).where(
            F.col('run_id')==result['run_id']).collect()
        if (len(runs)!=1 or runs[0].status!='succeeded' or runs[0].dataset_id!=result['dataset_id']
                or runs[0].bronze_batch_id!=batch):
            raise ValueError('Legacy Silver source changed within pinned build: '+kind)
        return previous
    manifest=capture(spark,INVENTORIES[kind])
    bind_build(contract,manifest,kind)
    return manifest


def static_files(kind, records):
    prefix = PurePosixPath(DATASETS[kind]); result = []
    for item in records:
        record = item['record']
        if record['dataset_id'] != DATASETS[kind]:
            raise ValueError('Legacy Silver source dataset mismatch')
        try:
            relative = PurePosixPath(item['relative_path']).relative_to(prefix).as_posix()
        except ValueError:
            raise ValueError('Legacy Silver source path mismatch') from None
        result.append(dict(relative_file=relative, uri=record['bronze_uri'],
                           sha256=record['sha256'], bytes=record['bytes']))
    return result


def cams_files(slices):
    return [dict(relative_file=r['name'], uri=r['uri'], sha256=r['sha256'], bytes=r['bytes']) for r in slices]


def static_silver(spark, kind, contract, batch, records, metadata=None):
    from legacy_ingest import ingest
    result = ingest(spark, DATASETS[kind], batch, static_files(kind, records))
    if kind == 'reference_admin':
        return dict(legacy_dataset_id=result['dataset_id'], legacy_run_id=result['run_id'])
    manifest = frozen_manifest(spark,contract,kind,result,batch)
    if kind == 'waqi':
        from legacy_waqi import materialize_pinned
        counts = materialize_pinned(spark, manifest, result['dataset_id'], records)
    elif kind == 'emissions':
        from legacy_emissions import materialize_pinned
        counts = materialize_pinned(spark, manifest, result['dataset_id'], records, batch)
    elif kind == 'geography':
        from legacy_geography import materialize_pinned
        counts = materialize_pinned(spark, manifest, result['dataset_id'], metadata, records)
    else:
        raise ValueError('Unsupported legacy static source')
    return dict(counts, legacy_dataset_id=result['dataset_id'], legacy_run_id=result['run_id'])


def cams_silver(spark, contract, batch, slices):
    from legacy_ingest import ingest
    result = ingest(spark, DATASETS['cams'], batch, cams_files(slices))
    manifest = frozen_manifest(spark,contract,'cams',result,batch)
    return dict(legacy_dataset_id=result['dataset_id'], legacy_run_id=result['run_id'])


def cams_gold(spark, contract, silver_entry, bronze_entry, start, end, policies):
    from aqi.engine import HOUR, local_day_bounds
    from legacy_cams import materialize_pinned
    import cams
    manifest = contract.get('legacy_cams_snapshots')
    if not manifest:
        raise ValueError('Legacy CAMS snapshot is not bound to build')
    verified = {(item['name'], item['sha256']): item['file_id'] for item in bronze_entry['slices']}
    lo = local_day_bounds(start)[0] - 11 * HOUR
    hi = local_day_bounds(end)[0]
    result = materialize_pinned(spark, manifest, silver_entry['result']['legacy_dataset_id'], lo, hi, verified)
    cube_pin = snapshot(spark, table('cams_cube')); grid_pin = snapshot(spark, table('cams_grid'))
    if not cube_pin or not grid_pin:
        raise ValueError('Materialized CAMS snapshot is missing')
    result.update(cams.compute(spark, start, end, policies, cube_snapshot=cube_pin, grid_snapshot=grid_pin))
    return result
