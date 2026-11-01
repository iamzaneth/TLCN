"""Spark/S3/source-contract preflight and additive Gold schema preparation before reset."""
import argparse,json
from pathlib import Path
from runtime import spark_session,snapshot,bootstrap,identifier,migrate_provider_aqi_columns
from pyspark.sql import functions as F
from environmental import POLICIES


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--dataset-id',required=True)
    p.add_argument('--expected-cams-snapshot',type=int,required=True)
    p.add_argument('--gold-schema',type=identifier,help='Prepare only this Gold namespace, without touching published rows')
    args=p.parse_args()
    if args.gold_schema and args.gold_schema!='gold' and not args.gold_schema.startswith(('gold_test_','gold_rebuild_')):
        raise ValueError('Gold preparation cannot target an upstream namespace')
    spark=spark_session()
    try:
        names=['dataset','cams_cube_standard','cams_cube_standard_source','cams_grid','cams_grid_point','ingestion_run','admin_unit','admin_boundary']
        inputs={n:snapshot(spark,'nessie.silver.'+n) for n in names}
        if any(v is None for v in inputs.values()) or inputs['cams_cube_standard']!=args.expected_cams_snapshot:
            raise ValueError('Required Silver snapshots are missing/changed; reset is blocked')
        def read(name):return spark.read.option('snapshot-id',str(inputs[name])).table('nessie.silver.'+name)
        dataset=read('dataset').filter(F.col('dataset_id')==args.dataset_id).collect()
        if len(dataset)!=1 or dataset[0].source_system!='cams' or dataset[0].source_version!='EAC4-hourly-v1':
            raise ValueError('Unreviewed CAMS dataset')
        contract=json.loads(Path('/opt/spark/work-dir/lakehouse/gold/contracts/cams-eac4-hourly-model-v2.json').read_text())
        expected={column:contract['unit'] for column in contract['pollutants']}
        expected.update({metric:unit for metric,(unit,quantity) in POLICIES.items()})
        if len(expected)!=20 or not set(expected).issubset(read('cams_cube_standard').columns):
            raise ValueError('CAMS physical schema is missing variables')
        success=read('ingestion_run').filter("status='succeeded'").select(F.col('run_id').alias('ingestion_run_id'))
        metadata=read('cams_cube_standard_source').filter(F.col('dataset_id')==args.dataset_id).join(success,'ingestion_run_id').collect()
        for metric,unit in expected.items():
            matches=[r for r in metadata if r.column_name==metric]
            if not matches or any(r.standard_unit!=unit or r.quality_status!='validated' or json.loads(r.conversion_metadata)['source_time']['stepType']!='instant' for r in matches):
                raise ValueError('Unreviewed variable: '+metric)
        cube=read('cams_cube_standard').filter(F.col('dataset_id')==args.dataset_id).join(success,'ingestion_run_id')
        if not cube.select('valid_time').limit(1).count():raise ValueError('No successful CAMS data')
        if read('admin_unit').filter('is_current AND parent_admin_unit_version_id IS NULL').count()!=34:
            raise ValueError('Reporting geography must have 34 provinces')
        if args.gold_schema:
            from schema_compatibility import inspect_schema
            path='/opt/spark/work-dir/lakehouse/gold/gold.sql'
            prefix='nessie.'+args.gold_schema+'.'
            bootstrap(spark,args.gold_schema,path)
            migrate_provider_aqi_columns(spark,args.gold_schema)
            env=prefix+'fact_environmental_hourly'
            for field,kind in [('vertical_support','STRING'),('source_resolution_minutes','INT'),('quality_status','STRING'),('missing_reason','STRING')]:
                if field not in spark.table(env).columns:spark.sql('ALTER TABLE '+env+' ADD COLUMN '+field+' '+kind)
            report=inspect_schema(spark,prefix,Path(path).read_text())
            print('GOLD_SCHEMA_PREFLIGHT '+json.dumps(report),flush=True)
            if report['differences']:raise ValueError('Incompatible Gold schema; reset blocked')
        print('GOLD_INPUT_PREFLIGHT_OK '+json.dumps(dict(dataset_id=args.dataset_id,variables=sorted(expected),snapshots=inputs)),flush=True)
    finally:spark.stop()

if __name__=='__main__':main()
