from datetime import date, datetime, timezone
import pytest
from legacy_waqi import adapt_station
from sources import identity


def fixture():
    source = dict(dataset_id='old-dataset', station_id='old-station', source_file='Hanoi.csv',
                  source_file_sha256='a' * 64, ingestion_run_id='run')
    row = dict(dataset_id='old-dataset', station_id='old-station', observation_date=date(2025, 1, 1),
               variable_id='pm', aqi_value=42, missing_reason=None, qc_flag='ok',
               source_file='Hanoi.csv', source_file_sha256='a' * 64,
               source_record_locator='csv:line=2', ingestion_run_id='run')
    return source, row, {('Hanoi.csv', 'a' * 64): 'verified-file'}


def test_station_preserves_gold_identity_and_local_date():
    source, row, files = fixture()
    location, series, rows = adapt_station(source, {'pm': 'pm25'}, [row], files)
    assert location['location_id'] == identity('waqi/historical', 'hanoi.csv')
    assert series['active_from'] == date(2025, 1, 1)
    pm = next(r for r in rows if r['metric'] == 'iaqi_pm25')
    assert pm['time_start_utc'] == datetime(2024, 12, 31, 17, tzinfo=timezone.utc)
    assert pm['value'] == 42 and pm['source_file_id'] == 'verified-file'
    overall = next(r for r in rows if r['metric'] == 'aqi')
    assert overall['value'] is None and overall['missing_reason'] == 'overall_aqi_field_absent'


def test_rejects_duplicate_and_unverified_source():
    source, row, files = fixture()
    with pytest.raises(ValueError, match='Duplicate'):
        adapt_station(source, {'pm': 'pm25'}, [row, row], files)
    with pytest.raises(ValueError, match='not verified'):
        adapt_station(source, {'pm': 'pm25'}, [row], {})


def test_rejects_inconsistent_missing_metadata():
    source, row, files = fixture()
    row.update(aqi_value=None, missing_reason=None, qc_flag='missing')
    with pytest.raises(ValueError, match='Inconsistent'):
        adapt_station(source, {'pm': 'pm25'}, [row], files)


def test_prepare_pinned_checks_runs_and_complete_bronze_inventory(monkeypatch):
    import sys
    import types
    import legacy_snapshots
    from legacy_waqi import prepare_pinned
    source, row, _ = fixture()
    variable = dict(station_id='old-station', variable_id='pm', source_column_name='pm25', last_seen_run_id='run')
    data = {
        'ingestion_run': [dict(run_id='run', status='succeeded')],
        'waqi_station_source': [source],
        'waqi_station_variable': [variable],
        'waqi_daily_observation': [row],
    }
    class Row:
        def __init__(self, value): self.value = value
        def asDict(self, recursive=True): return self.value
    class Frame:
        def __init__(self, rows): self.rows = rows
        def where(self, predicate): return self
        def toLocalIterator(self): return iter(Row(value) for value in self.rows)
    monkeypatch.setattr(legacy_snapshots, 'read', lambda spark, manifest, name: Frame(data[name.rsplit('.', 1)[-1]]))
    class Column:
        def __eq__(self, other): return True
    sql = types.ModuleType('pyspark.sql')
    sql.functions = types.SimpleNamespace(col=lambda name: Column())
    monkeypatch.setitem(sys.modules, 'pyspark', types.ModuleType('pyspark'))
    monkeypatch.setitem(sys.modules, 'pyspark.sql', sql)
    bronze = [dict(relative_path='waqi/historical/Hanoi.csv', record=dict(dataset_id='waqi/historical', sha256='a' * 64, file_id='file'))]
    locations, series, observations = prepare_pinned(None, {}, 'old-dataset', bronze)
    assert len(locations) == len(series) == 1 and len(observations) == 2
    data['ingestion_run'].append(dict(run_id='failed', status='failed'))
    row['ingestion_run_id'] = 'failed'
    with pytest.raises(ValueError, match='incomplete ingestion'):
        prepare_pinned(None, {}, 'old-dataset', bronze)
    row['ingestion_run_id'] = 'run'
    with pytest.raises(ValueError, match='differs from Bronze'):
        prepare_pinned(None, {}, 'old-dataset', [])
