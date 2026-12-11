"""Create a grain-partitioned copy of each native benchmark measurement fact."""
import argparse
import json
import re
import sys

sys.path.insert(0, '/opt/spark/work-dir/jobs/lakehouse')
from core import spark_session


FACTS = ('fact_pollutant_measurement', 'fact_environmental_measurement', 'fact_pollutant_iaqi')
SCALES = (2, 5, 10, 20)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--schema', required=True)
    parser.add_argument('--source-snapshots', type=int, nargs=len(FACTS), required=True,
                        metavar='SNAPSHOT', help='20-year source pins in pollutant/environmental/IAQI order')
    parser.add_argument('--resume', action='store_true')
    args = parser.parse_args()
    if not re.fullmatch(r'perf_dashboard_[a-z0-9_]+', args.schema) or min(args.source_snapshots) <= 0:
        parser.error('Expected an isolated perf_dashboard_ schema and positive snapshot IDs')

    schema = 'nessie.' + args.schema
    spark = spark_session()
    spark.conf.set('spark.sql.shuffle.partitions', '48')
    try:
        for name, source_pin in zip(FACTS, args.source_snapshots):
            source = schema + '.' + name
            target_name = name + '_partitioned'
            target = schema + '.' + target_name
            checkpoint_ids = []
            if spark.catalog.tableExists(target):
                if not args.resume:
                    raise ValueError(f'{target} exists. Use --resume to continue an interrupted copy.')
                props = {row.key: row.value for row in spark.sql(f'SHOW TBLPROPERTIES {target}').collect()}
                if props.get('benchmark.source_snapshot') != str(source_pin):
                    raise ValueError(f'Source snapshot changed for {target}')
                checkpoints = spark.sql(f'SELECT snapshot_id, operation FROM {target}.snapshots ORDER BY committed_at').collect()
                if len(checkpoints) > len(SCALES) or any(row.operation != 'append' for row in checkpoints):
                    raise ValueError(f'Unexpected snapshot history for {target}')
                checkpoint_ids = [row.snapshot_id for row in checkpoints]
            before = 2026
            for index, years in enumerate(SCALES):
                after = 2026 - years
                if index == len(checkpoint_ids):
                    # 17:00 UTC is midnight on the next date in Vietnam.
                    query = (f'SELECT * FROM {source} VERSION AS OF {source_pin} '
                             f"WHERE period_start_utc >= TIMESTAMP '{after - 1}-12-31 17:00:00' "
                             f"AND period_start_utc < TIMESTAMP '{before - 1}-12-31 17:00:00'")
                    if index == 0:
                        spark.sql(f'CREATE TABLE {target} USING iceberg '
                                  'PARTITIONED BY (months(period_start_utc), granularity) '
                                  "TBLPROPERTIES ('write.parquet.compression-codec'='zstd', "
                                  f"'benchmark.source_snapshot'='{source_pin}') AS {query}").collect()
                    else:
                        spark.sql(f'INSERT INTO {target} {query}').collect()
                    head = spark.sql(f'SELECT snapshot_id FROM {target}.snapshots ORDER BY committed_at DESC LIMIT 1').first()
                    checkpoint_ids.append(head.snapshot_id)
                print('AQ_GRAIN_CHECKPOINT', json.dumps(dict(fact=name, table=target_name, years=years,
                                                           snapshot=checkpoint_ids[index])), flush=True)
                before = after
    finally:
        spark.stop()


if __name__ == '__main__':
    main()
