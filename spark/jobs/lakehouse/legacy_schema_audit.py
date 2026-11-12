"""Read-only legacy schema, CAMS provenance and snapshot-retention audit.

Never bootstraps, alters tables, expires snapshots or invents missing metadata.
Use before a planned migration/re-ingestion against an existing catalog.
"""
import json
from pathlib import Path
import re
from core import encoded


def schema_contracts(spark):
    from pyspark.sql.types import StructType
    ddl=(Path(__file__).resolve().parent.parent/'silver/legacy_silver.sql').read_text()
    expected={}
    for name,columns in re.findall(r'CREATE TABLE IF NOT EXISTS ([\w.]+)\s*\((.*?)\)\s*USING iceberg',ddl,re.S):
        parsed=spark._jsparkSession.sessionState().sqlParser().parseTableSchema(columns)
        expected[name]=StructType.fromJson(json.loads(parsed.json()))
    return expected


def require_tables(spark,names):
    """Refuse existing incompatible extension tables before any ingestion write."""
    contracts=schema_contracts(spark)
    for name in names:
        expected=contracts[name]
        actual=spark.table(name).schema
        if set(actual.names)!=set(expected.names) or any(actual[field.name].dataType!=field.dataType for field in expected):
            raise ValueError('Explicit legacy schema migration required: '+name)


def inspect(spark):
    from pyspark.sql import functions as F
    expected=schema_contracts(spark)
    report=dict(read_only=True,missing_tables=[],schema_differences=[],table_locations={},actions=[])
    for name,schema in expected.items():
        if not spark.catalog.tableExists(name):
            report['missing_tables'].append(name);continue
        actual=spark.table(name).schema
        for field in schema:
            if field.name not in actual.names:
                report['schema_differences'].append(dict(table=name,column=field.name,kind='missing_column'))
            elif field.dataType!=actual[field.name].dataType:
                report['schema_differences'].append(dict(table=name,column=field.name,kind='type_mismatch',
                    expected=field.dataType.simpleString(),actual=actual[field.name].dataType.simpleString()))
        extra=set(actual.names)-set(schema.names)
        if extra:report['schema_differences'].append(dict(table=name,kind='extra_columns',columns=sorted(extra)))
        iceberg=spark._jvm.org.apache.iceberg.spark.Spark3Util.loadIcebergTable(spark._jsparkSession,name)
        report['table_locations'][name]=str(iceberg.location())
    cubes='nessie.silver.cams_cube_standard';metadata='nessie.silver.cams_message_metadata'
    if spark.catalog.tableExists(cubes):
        keys=['dataset_id','grid_id','valid_time','bronze_batch_id','ingestion_run_id']
        cube=spark.table(cubes).select(*keys)
        if spark.catalog.tableExists(metadata):
            complete=spark.table(metadata).groupBy(*keys).agg(F.countDistinct('column_name').alias('fields')).where('fields=20')
            missing=cube.join(complete,keys,'left_anti').count()
        else:missing=cube.count()
        report['cams_cube_rows_without_complete_metadata']=missing
        if missing:
            report['actions'].append(dict(kind='verified_archive_reingestion',
                reason='CAMS message metadata cannot be recovered from wide arrays',
                procedure='New build identity and definition; verified Bronze -> Silver from retained GRIB; validate cube/run/batch metadata parity before Gold. Do not resume old build or synthesize uvRelativeToGrid.'))
    if report['missing_tables']:
        report['actions'].append(dict(kind='additive_tables',tables=report['missing_tables'],
            procedure='Bootstrap missing tables only under the writer/build lease. Existing table schemas must be inspected separately.'))
    if report['schema_differences']:
        report['actions'].append(dict(kind='review_schema_migration',
            procedure='Do not ingest through unknown schema drift. Prepare an explicit column/type migration and rehearse it in the isolated catalog first. No automatic cast or table replacement.'))
    try:
        from retention import inventory
        report['retention']=inventory(spark)
    except Exception as exc:
        report['retention_error']=str(exc)[:2000]
    report['ownership_check']='Locations reported only. Catalog/object-store ownership and write access require operator inspection; no write probe was performed.'
    report['geography_change']='Identity, component and provider mapping changes still require a complete dependent rebuild; adapters reject unsupported partial migrations.'
    report['ready_for_ingest']=not (report['missing_tables'] or report['schema_differences'] or
        report.get('cams_cube_rows_without_complete_metadata') or report.get('retention_error') or
        report.get('retention',{}).get('missing_references'))
    return report


if __name__=='__main__':
    from core import spark_session
    spark=spark_session(master='local[1]')
    try:print('AQ_LEGACY_SCHEMA_AUDIT '+encoded(inspect(spark)),flush=True)
    finally:spark.stop()
