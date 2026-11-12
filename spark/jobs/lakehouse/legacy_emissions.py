"""Translate Climate TRACE legacy Silver rows into current Gold inputs."""
from datetime import timedelta
import math
from sources import identity

DATASET = 'climate_trace/climate_trace_vietnam'


def adapt(aggregates, observations, sources, variables, verified_files, successful_runs, batch_id):
    """Translate a validated, pinned legacy snapshot without writing tables.

    ``verified_files`` maps (source_file, sha256) to verified Bronze file IDs;
    ``variables`` maps variable_id to the native gas name.
    """
    source_map = {}
    for source in sources:
        if source['last_seen_run_id'] not in successful_runs:
            raise ValueError('Emission source is from an incomplete run')
        if source['source_id'] in source_map:
            raise ValueError('Duplicate emission source')
        source_map[source['source_id']] = source
    result, keys = [], set()
    for row, is_source in [(r, False) for r in aggregates] + [(r, True) for r in observations]:
        if row['ingestion_run_id'] not in successful_runs:
            raise ValueError('Emission observation is from an incomplete run')
        file_id = verified_files.get((row['source_file'], row['source_file_sha256']))
        if not file_id:
            raise ValueError('Emission Bronze source is not verified')
        gas = variables.get(row['variable_id'])
        if not gas:
            raise ValueError('Unknown emission variable')
        lo = row['period_start']; hi = row['period_end'] + timedelta(days=1)
        if hi <= lo:
            raise ValueError('Invalid emission period')
        quantity = row['emission_quantity_native']
        if quantity is None or isinstance(quantity, bool) or not math.isfinite(float(quantity)):
            raise ValueError('Invalid emission quantity')
        entity = source_map.get(row.get('source_id')) if is_source else None
        if is_source and (not entity or entity['dataset_id'] != row['dataset_id']):
            raise ValueError('Emission source metadata is absent or belongs to another dataset')
        source_id = entity['source_native_id'] if entity else None
        level = 'source' if entity else row['aggregation_level']
        sector = entity['sector'] if entity else row['sector']
        subsector = entity['subsector'] if entity else row['subsector']
        record_id = identity(DATASET, level, source_id, sector, subsector, gas, lo, hi)
        if record_id in keys:
            raise ValueError('Duplicate canonical emission key')
        keys.add(record_id)
        result.append(dict(record_id=record_id, dataset_id=DATASET, aggregation_level=level,
            source_id=source_id, source_type=entity['source_type'] if entity else None,
            sector=sector, subsector=subsector, gas=gas, period_start=lo, period_end=hi,
            period_status='partial_year' if entity and lo.year == 2026 else 'source_reported',
            quantity=float(quantity), unit=None, unit_status='unverified',
            latitude=row.get('latitude') if entity else None, longitude=row.get('longitude') if entity else None,
            source_file_id=file_id, source_record=row['source_record_locator'], batch_id=batch_id))
    return result


def prepare_pinned(spark, manifest, dataset_id, bronze_records, batch_id):
    """Read a complete pinned Climate TRACE snapshot and prepare Gold inputs."""
    from pathlib import PurePosixPath
    from legacy_snapshots import EMISSION_TABLES, read
    from pyspark.sql import functions as F

    def records(name, filter_dataset=True):
        df = read(spark, manifest, 'nessie.silver.' + name, EMISSION_TABLES)
        if filter_dataset:
            df = df.where(F.col('dataset_id') == dataset_id)
        return [r.asDict(recursive=True) for r in df.toLocalIterator()]
    runs = records('ingestion_run')
    successful = {r['run_id'] for r in runs if r['status'] == 'succeeded'}
    if not successful:
        raise ValueError('No successful emission ingestion run')
    all_variables = records('variable', False)
    variables = {}
    for var in all_variables:
        if var['source_system'] != 'climate_trace':
            continue
        if var['variable_id'] in variables:
            raise ValueError('Duplicate emission variable')
        variables[var['variable_id']] = var['source_variable']
    verified_files = {}
    for item in bronze_records:
        rec = item['record']; path = PurePosixPath(item['relative_path'])
        try:
            rel = path.relative_to(PurePosixPath(DATASET)).as_posix()
        except ValueError:
            raise ValueError('Foreign emission Bronze path') from None
        key = rel, rec['sha256']
        if rec['dataset_id'] != DATASET or key in verified_files or not rec['file_id']:
            raise ValueError('Invalid emission Bronze inventory')
        verified_files[key] = rec['file_id']
    aggregates = records('emission_aggregate')
    observations = records('emission_source_observation')
    sources = records('emission_source')
    if not aggregates and not observations:
        raise ValueError('Legacy emission snapshot is empty')
    referenced = {(r['source_file'], r['source_file_sha256']) for r in aggregates + observations}
    if referenced != set(verified_files):
        raise ValueError('Emission legacy source inventory differs from Bronze')
    return adapt(aggregates, observations, sources, variables, verified_files, successful, batch_id)


def materialize_pinned(spark, manifest, dataset_id, bronze_records, batch_id):
    """Reconcile a complete legacy emission snapshot under the writer lease."""
    from core import KEYS, frame, table
    from incremental import reconcile
    from pyspark.sql import functions as F
    output = prepare_pinned(spark, manifest, dataset_id, bronze_records, batch_id)
    changes = reconcile(spark, table('emission'), frame(spark, 'emission', output),
                        KEYS['emission'], F.col('dataset_id') == DATASET)
    return {'records': len(output), 'changes': changes, 'unit_policy': 'unknown_retained_null',
            'aggregation_levels': sorted({row['aggregation_level'] for row in output})}
