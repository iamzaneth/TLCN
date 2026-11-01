"""Compare deployed Spark schemas to executable DDL; optional additive bootstrap only."""
import argparse
import json
import re
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from runtime import spark_session,bootstrap,identifier
from schema_compatibility import inspect_schema

p=argparse.ArgumentParser();p.add_argument('--schemas',nargs='+',required=True);p.add_argument('--bootstrap',action='store_true')
a=p.parse_args();spark=spark_session()
try:
    ddl=Path('/opt/spark/work-dir/lakehouse/gold/gold.sql').read_text()
    report={}
    for schema in a.schemas:
        identifier(schema)
        if a.bootstrap:bootstrap(spark,schema,'/opt/spark/work-dir/lakehouse/gold/gold.sql')
        report[schema]=inspect_schema(spark,'nessie.'+schema+'.',ddl)
    print('GOLD_SCHEMA_AUDIT '+json.dumps(report),flush=True)
    if any(r['differences'] for r in report.values()):raise ValueError('Physical schema drift')
finally:spark.stop()
