"""Translate one historical WAQI station from legacy Silver to Gold inputs.

This is a pure adapter: callers must select a single successful legacy Silver
snapshot and resolve every source file against the archived Bronze inventory.
It does not write tables or decide which snapshot is safe to publish.
"""
from datetime import datetime, time, timedelta, timezone
from pathlib import PurePosixPath

from sources import encoded, identity, observation, series_row

DATASET = 'waqi/historical'
METRICS = {'pm25', 'pm10', 'o3', 'no2', 'so2', 'co', 'aqi'}
VN = timezone(timedelta(hours=7))


def adapt_station(station_source, variables, observations, file_ids):
    """Return canonical location, series and observations for one station.

    ``variables`` maps legacy variable IDs to source column names, and
    ``file_ids`` maps (relative path, SHA-256) to verified Bronze file IDs.
    The adapter intentionally rejects incomplete or ambiguous input.
    """
    path = station_source['source_file']
    sha = station_source['source_file_sha256']
    name = PurePosixPath(path).name
    if not path or not name or path.startswith('/') or '..' in PurePosixPath(path).parts:
        raise ValueError('Invalid WAQI source path')
    if (path, sha) not in file_ids or not file_ids[path, sha]:
        raise ValueError('WAQI Bronze file identity is not verified')
    file_id = file_ids[path, sha]
    station_id = station_source['station_id']
    dataset_id = station_source['dataset_id']
    location_id = identity(DATASET, name.casefold())
    location = dict(location_id=location_id, location_grain='station', name=PurePosixPath(name).stem,
        province_id=None, latitude=None, longitude=None, mapping_status='unverified',
        spatial_representation='station_point', metadata_json=encoded({'source_filename_label_only': True}))
    series = series_row(DATASET, 'waqi', location_id, 'station', 'waqi-native-unspecified-v1',
        'provider_native', 'station_point', 'native_daily', 'station_reference')
    result = []
    seen = set()
    days = set()
    for row in observations:
        if row['dataset_id'] != dataset_id or row['station_id'] != station_id:
            raise ValueError('WAQI observation belongs to another dataset or station')
        if (row['source_file'], row['source_file_sha256']) != (path, sha):
            raise ValueError('WAQI observation source does not match station source')
        column = variables.get(row['variable_id'])
        if column not in METRICS:
            raise ValueError('Unknown WAQI variable')
        day = row['observation_date']
        key = (day, column)
        if key in seen:
            raise ValueError('Duplicate WAQI station/date/metric')
        seen.add(key); days.add(day)
        value = row['aqi_value']
        missing = row['missing_reason']
        if row['qc_flag'] not in ('ok', 'missing'):
            raise ValueError('Unsupported WAQI quality flag')
        if (value is None) != bool(missing) or (value is None) != (row['qc_flag'] == 'missing'):
            raise ValueError('Inconsistent WAQI missing value and quality metadata')
        if value is not None and (isinstance(value, bool) or not isinstance(value, int) or value < 0):
            raise ValueError('Invalid WAQI AQI value')
        if value is not None:
            value = float(value)
        at = datetime.combine(day, time.min, VN).astimezone(timezone.utc)
        metric = column if column == 'aqi' else 'iaqi_' + column
        record = row.get('source_record_locator')
        if not record:
            raise ValueError('WAQI source record locator is required')
        result.append(observation(series['series_id'], metric, at, day, 'daily', value, 'AQI', file_id,
            record, row['ingestion_run_id'], missing_reason=missing))
    if not days:
        raise ValueError('WAQI station has no observations')
    for day in sorted(days):
        if (day, 'aqi') not in seen:
            at = datetime.combine(day, time.min, VN).astimezone(timezone.utc)
            result.append(observation(series['series_id'], 'aqi', at, day, 'daily', None, 'AQI', file_id,
                'derived:overall-aqi-absent:' + day.isoformat(), station_source['ingestion_run_id'],
                missing_reason='overall_aqi_field_absent'))
    series.update(active_from=min(days), active_until=max(days) + timedelta(days=1))
    return location, series, result


def prepare_pinned(spark, manifest, dataset_id, bronze_records):
    """Build WAQI rows from pinned legacy tables and verified Bronze inventory.

    All records must belong to completed ingestion attempts. No table writes or
    publication occur here. The caller must publish the manifest with the build.
    """
    from legacy_snapshots import read
    from pyspark.sql import functions as F

    def records(table_name, predicate=None):
        frame = read(spark, manifest, 'nessie.silver.' + table_name)
        if predicate is not None:
            frame = frame.where(predicate)
        return [row.asDict(recursive=True) for row in frame.toLocalIterator()]

    runs = records('ingestion_run', F.col('dataset_id') == dataset_id)
    successful = {r['run_id'] for r in runs if r['status'] == 'succeeded'}
    if not successful:
        raise ValueError('No successful WAQI legacy ingestion run')
    stations = records('waqi_station_source', F.col('dataset_id') == dataset_id)
    variables = records('waqi_station_variable', F.col('dataset_id') == dataset_id)
    observations = records('waqi_daily_observation', F.col('dataset_id') == dataset_id)
    if not stations or not observations:
        raise ValueError('Legacy WAQI source snapshot is empty')
    bronze = {}
    for item in bronze_records:
        record = item['record']
        path = PurePosixPath(item['relative_path'])
        prefix = PurePosixPath(DATASET)
        try:
            relative = path.relative_to(prefix).as_posix()
        except ValueError:
            raise ValueError('WAQI Bronze inventory contains another dataset') from None
        if record['dataset_id'] != DATASET or (relative, record['sha256']) in bronze:
            raise ValueError('Duplicate or foreign WAQI Bronze inventory item')
        bronze[relative, record['sha256']] = record['file_id']
    if {(r['source_file'], r['source_file_sha256']) for r in stations} != set(bronze):
        raise ValueError('WAQI legacy station inventory differs from Bronze')
    by_station = {}
    for row in observations:
        if row['ingestion_run_id'] not in successful:
            raise ValueError('WAQI observation came from an incomplete ingestion run')
        by_station.setdefault(row['station_id'], []).append(row)
    variable_map = {}
    for row in variables:
        if row['last_seen_run_id'] not in successful:
            raise ValueError('WAQI variable came from an incomplete ingestion run')
        key = row['station_id'], row['variable_id']
        if key in variable_map:
            raise ValueError('Duplicate WAQI variable mapping')
        variable_map[key] = row['source_column_name']
    locations, series, output = [], [], []
    station_ids, location_ids = set(), set()
    for source in stations:
        station_id = source['station_id']
        if source['ingestion_run_id'] not in successful:
            raise ValueError('WAQI station came from an incomplete ingestion run')
        if station_id in station_ids:
            raise ValueError('Duplicate WAQI station mapping')
        station_ids.add(station_id)
        columns = {variable: column for (station, variable), column in variable_map.items() if station == station_id}
        location, entry, rows = adapt_station(source, columns, by_station.pop(station_id, []), bronze)
        if location['location_id'] in location_ids:
            raise ValueError('Multiple WAQI source files resolve to the same Gold station')
        location_ids.add(location['location_id'])
        locations.append(location); series.append(entry); output.extend(rows)
    if by_station:
        raise ValueError('WAQI observations contain an unknown station')
    return locations, series, output


def materialize_pinned(spark, manifest, dataset_id, bronze_records):
    """Stage canonical WAQI inputs for the existing Gold computation.

    Must be called under the coordinated writer lease, after the manifest is
    bound to the build contract. The caller owns snapshot/recovery/publication.
    """
    from core import KEYS, frame, table, upsert
    from incremental import reconcile
    from pyspark.sql import functions as F

    locations, series, observations = prepare_pinned(spark, manifest, dataset_id, bronze_records)
    grouped = {}
    for row in observations:
        grouped.setdefault(row['series_id'], []).append(row)
    if set(grouped) != {row['series_id'] for row in series}:
        raise ValueError('Incomplete WAQI series input')
    # The legacy reader validates the complete input before any writes.
    upsert(spark, 'location', locations)
    upsert(spark, 'series', series)
    for series_id, entries in grouped.items():
        reconcile(spark, table('observation'), frame(spark, 'observation', entries),
                  KEYS['observation'], F.col('series_id') == series_id)
    return {'stations': len(series), 'scalar_observations': len(observations),
            'files_with_native_overall_aqi': sum(
                any(row['metric'] == 'aqi' and row['missing_reason'] != 'overall_aqi_field_absent'
                    for row in entries) for entries in grouped.values())}
