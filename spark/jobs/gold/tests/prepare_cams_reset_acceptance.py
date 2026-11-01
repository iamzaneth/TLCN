"""Copy bounded real Gold records into a disposable reset-test namespace only."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from runtime import spark_session

spark=spark_session()
try:
    target='nessie.gold_test_cams_reset_acceptance_20261031.'
    pilot='nessie.gold_test_model_aqi_1day.'
    if spark.catalog.databaseExists('nessie.gold_test_cams_reset_acceptance_20261031'):
        raise ValueError('Acceptance namespace already exists; never overwrite existing test evidence')
    spark.sql('CREATE NAMESPACE nessie.gold_test_cams_reset_acceptance_20261031')
    queries={
        'gold_release':f"SELECT * FROM {pilot}gold_release UNION ALL SELECT * FROM nessie.gold.gold_release WHERE channel='native_sources'",
        'gold_current_release':f"SELECT * FROM {pilot}gold_current_release UNION ALL SELECT * FROM nessie.gold.gold_current_release WHERE channel='native_sources'",
        'gold_timeline':f'SELECT * FROM {pilot}gold_timeline',
        'gold_timeline_current':f'SELECT * FROM {pilot}gold_timeline_current',
        'dim_air_quality_series':f'SELECT * FROM {pilot}dim_air_quality_series',
        'fact_model_aqi_daily':f'SELECT * FROM {pilot}fact_model_aqi_daily',
        'gold_serving_manifest':f'SELECT * FROM {pilot}gold_serving_manifest',
        'serve_air_quality_daily':f'SELECT * FROM {pilot}serve_air_quality_daily',
        'fact_waqi_station_daily_native':'SELECT * FROM nessie.gold.fact_waqi_station_daily_native LIMIT 1',
    }
    for name,query in queries.items():
        spark.sql('CREATE TABLE '+target+name+" USING iceberg TBLPROPERTIES ('format-version'='2') AS "+query)
    print('RESET_ACCEPTANCE_PREPARED: isolated copied records only; no production mutation',flush=True)
finally:spark.stop()
