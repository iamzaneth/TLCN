"""Translate a legacy wide CAMS cube row to current Gold input records."""
import json
from core import encoded, identity
from physics import CONTRACTS
from grib import FIELD_SPECS

MODEL = frozenset({'co', 'no2', 'so2', 'o3', 't_model', 'q_model'})


def adapt_cube(cube, grid, points, metadata, source_files):
    """Adapt one fully validated cube row; no writes or catalog reads.

    ``metadata`` and ``source_files`` map each physical metric to its matching
    legacy metadata row and verified Bronze file ID. Inputs must come from
    pinned snapshots and successful attempts of the same batch.
    """
    if set(metadata) != set(CONTRACTS) or set(source_files) != set(CONTRACTS):
        raise ValueError('Incomplete CAMS metric metadata or Bronze provenance')
    if cube['grid_id'] != grid['grid_id']:
        raise ValueError('CAMS cube grid differs from grid metadata')
    ordered = sorted(points, key=lambda row: row['grid_point_id'])
    if not ordered or [row['grid_point_id'] for row in ordered] != list(range(len(ordered))):
        raise ValueError('CAMS grid point indexes must be contiguous')
    if any(row['grid_id'] != grid['grid_id'] for row in ordered):
        raise ValueError('CAMS point belongs to another grid')
    if len(ordered) != grid['row_count'] * grid['column_count']:
        raise ValueError('CAMS grid shape differs from its points')
    coordinates = ([row['latitude'] for row in ordered], [row['longitude'] for row in ordered])
    grid_id = identity('ordered-cams-grid', coordinates)
    output = []
    for metric, contract in CONTRACTS.items():
        info = metadata[metric]
        if any(info[key] != cube[key] for key in ('dataset_id', 'valid_time', 'grid_id', 'bronze_batch_id', 'ingestion_run_id')):
            raise ValueError('CAMS message provenance does not match its cube')
        if info['column_name'] != metric or not source_files[metric]:
            raise ValueError('CAMS metric source is not verified')
        raw = json.loads(info['metadata_json'])
        if (not isinstance(raw, dict) or raw.get('paramId') != FIELD_SPECS[metric][0]
                or raw.get('shortName') != FIELD_SPECS[metric][1] or raw.get('units') != contract[0]):
            raise ValueError('CAMS physical metadata mismatch')
        values = cube[metric]
        if values is None or len(values) != len(ordered):
            raise ValueError('CAMS field length differs from its grid')
        output.append(dict(grid_id=grid_id, valid_time_utc=cube['valid_time'], metric=metric,
            values=values, unit=contract[2], vertical_support='model_level_60' if metric in MODEL else 'model_surface',
            source_file_id=source_files[metric], batch_id=cube['bronze_batch_id'],
            conversion_json=encoded({'contract': 'EAC4-L60-SI-v1', 'metadata': raw})))
    return grid_id, output


def prepare_pinned(spark, manifest, dataset_id, start_utc, end_utc, verified_files, allowed_batches=None):
    """Read a bounded legacy CAMS scope from Iceberg snapshots; no writes."""
    from legacy_snapshots import CAMS_TABLES, read
    from pyspark.sql import functions as F
    if start_utc >= end_utc:
        raise ValueError('Invalid CAMS scope')
    def frame(name):
        return read(spark, manifest, 'nessie.silver.' + name, CAMS_TABLES)
    def records(df):
        return [row.asDict(recursive=True) for row in df.toLocalIterator()]
    runs = records(frame('ingestion_run').where(F.col('dataset_id') == dataset_id))
    successful = {row['run_id'] for row in runs if row['status'] == 'succeeded'}
    if not successful:
        raise ValueError('No successful CAMS legacy ingestion run')
    cubes = records(frame('cams_cube_standard').where(
        (F.col('dataset_id') == dataset_id) & (F.col('valid_time') >= F.lit(start_utc)) &
        (F.col('valid_time') <= F.lit(end_utc))))
    if allowed_batches is not None:
        cubes=[row for row in cubes if row['bronze_batch_id'] in allowed_batches]
    if not cubes:
        raise ValueError('CAMS scope contains no legacy cube rows')
    grids = {r['grid_id']: r for r in records(frame('cams_grid').where(F.col('dataset_id') == dataset_id))}
    points_by_grid = {}
    for point in records(frame('cams_grid_point')):
        points_by_grid.setdefault(point['grid_id'], []).append(point)
    metadata_by_key = {}
    metadata_rows = records(frame('cams_message_metadata').where(
        (F.col('dataset_id') == dataset_id) & (F.col('valid_time') >= F.lit(start_utc)) &
        (F.col('valid_time') <= F.lit(end_utc))))
    for row in metadata_rows:
        if allowed_batches is not None and row['bronze_batch_id'] not in allowed_batches:
            continue
        key = row['grid_id'], row['valid_time'], row['column_name']
        if key in metadata_by_key:
            raise ValueError('Duplicate CAMS message metadata')
        metadata_by_key[key] = row
    source_by_key = {}
    for row in records(frame('cams_cube_standard_source').where(F.col('dataset_id') == dataset_id)):
        if allowed_batches is not None and row['bronze_batch_id'] not in allowed_batches:
            continue
        key = row['bronze_batch_id'], row['column_name']
        if key in source_by_key:
            raise ValueError('Duplicate CAMS metric source')
        source_by_key[key] = row
    outputs = []; result_grids = {}; used = set()
    for cube in cubes:
        if cube['ingestion_run_id'] not in successful:
            raise ValueError('CAMS cube came from incomplete ingestion')
        grid = grids.get(cube['grid_id'])
        if not grid or grid['ingestion_run_id'] not in successful:
            raise ValueError('CAMS grid is missing or incomplete')
        selected = {}; files = {}
        for metric in CONTRACTS:
            key = cube['grid_id'], cube['valid_time'], metric
            row = metadata_by_key.get(key)
            source = source_by_key.get((cube['bronze_batch_id'], metric))
            if not row or not source or source['ingestion_run_id'] not in successful:
                raise ValueError('Missing CAMS message metadata or successful source')
            file_id = verified_files.get((source['source_file'], source['source_file_sha256']))
            if not file_id:
                raise ValueError('CAMS Bronze provenance not verified')
            selected[metric] = row; files[metric] = file_id; used.add(key)
        grid_id, rows = adapt_cube(cube, grid, points_by_grid.get(cube['grid_id'], []), selected, files)
        ref = json.loads(selected['aod550']['metadata_json'])
        points = sorted(points_by_grid[cube['grid_id']], key=lambda p: p['grid_point_id'])
        current_grid = dict(grid_id=grid_id, latitudes=[p['latitude'] for p in points],
            longitudes=[p['longitude'] for p in points], ni=grid['column_count'], nj=grid['row_count'],
            di=grid['longitude_increment'], dj=grid['latitude_increment'], metadata_json=encoded(ref))
        if grid_id in result_grids and result_grids[grid_id] != current_grid:
            # Metadata may vary in time; grid attributes must remain stable.
            previous = dict(result_grids[grid_id]); current = dict(current_grid)
            previous.pop('metadata_json'); current.pop('metadata_json')
            if previous != current:
                raise ValueError('CAMS grid attributes changed within scope')
        else:
            result_grids[grid_id] = current_grid
        outputs.extend(rows)
    if used != set(metadata_by_key):
        raise ValueError('CAMS metadata has no matching completed cube')
    return list(result_grids.values()), outputs


def materialize_pinned(spark, manifest, dataset_id, start_utc, end_utc, verified_files, allowed_batches=None):
    """Stage a bounded, validated legacy cube for existing CAMS Gold code."""
    from core import KEYS, frame, table, upsert
    from pyspark.sql import functions as F
    grids, rows = prepare_pinned(spark, manifest, dataset_id, start_utc, end_utc, verified_files,allowed_batches)
    if len(grids) != 1:
        raise ValueError('CAMS Gold currently requires exactly one ordered grid')
    existing = spark.table(table('cams_cube')).where(
        (F.col('valid_time_utc') >= F.lit(start_utc)) & (F.col('valid_time_utc') <= F.lit(end_utc)))
    desired_keys = frame(spark, 'cams_cube', rows).select(*KEYS['cams_cube'])
    if existing.select(*KEYS['cams_cube']).join(desired_keys, KEYS['cams_cube'], 'left_anti').limit(1).count():
        raise ValueError('Existing CAMS scope contains unrepresented rows; explicit correction required')
    upsert(spark, 'cams_grid', grids)
    # Limit each MERGE to a small number of wide array records.
    for i in range(0, len(rows), 2400):
        upsert(spark, 'cams_cube', rows[i:i + 2400])
    return {'grid_id': grids[0]['grid_id'], 'cube_rows': len(rows)}
