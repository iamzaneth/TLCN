"""Local Spark check for the legacy WAQI adapter; no catalog or writes."""
from datetime import date
from pyspark.sql import SparkSession
import legacy_snapshots
from legacy_waqi import prepare_pinned

spark = SparkSession.builder.master('local[1]').appName('legacy-waqi-adapter-check').getOrCreate()
spark.sparkContext.setLogLevel('ERROR')
try:
    sha = 'a' * 64
    tables = {
        'ingestion_run': spark.createDataFrame([('ds', 'r1', 'succeeded')], 'dataset_id string, run_id string, status string'),
        'waqi_station_source': spark.createDataFrame([('ds', 'station', 'Hanoi.csv', sha, 'r1')], 'dataset_id string, station_id string, source_file string, source_file_sha256 string, ingestion_run_id string'),
        'waqi_station_variable': spark.createDataFrame([('ds', 'station', 'pm', 'pm25', 'r1')], 'dataset_id string, station_id string, variable_id string, source_column_name string, last_seen_run_id string'),
        'waqi_daily_observation': spark.createDataFrame([('ds', 'station', date(2025,1,1), 'pm', 42, None, 'ok', 'Hanoi.csv', sha, 'csv:date=2025-01-01', 'r1')], 'dataset_id string, station_id string, observation_date date, variable_id string, aqi_value int, missing_reason string, qc_flag string, source_file string, source_file_sha256 string, source_record_locator string, ingestion_run_id string'),
    }
    legacy_snapshots.read = lambda session, manifest, name: tables[name.rsplit('.', 1)[-1]]
    inventory = [dict(relative_path='waqi/historical/Hanoi.csv', record=dict(dataset_id='waqi/historical', sha256=sha, file_id='file'))]
    locations, series, observations = prepare_pinned(spark, {}, 'ds', inventory)
    assert len(locations) == len(series) == 1
    assert {r['metric'] for r in observations} == {'iaqi_pm25', 'aqi'}
    assert next(r for r in observations if r['metric'] == 'iaqi_pm25')['value'] == 42
    print('LEGACY_WAQI_SPARK_INTEGRATION_PASSED', flush=True)
finally:
    spark.stop()
