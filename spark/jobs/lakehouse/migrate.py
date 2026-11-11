"""Copy an audited publication into canonical tables without altering its catalog.

spark-submit migrate.py --inventory <baseline-publication.json> [--activate]
The inventory is evidence, never a configurable runtime fallback. Every source
snapshot is read explicitly. Destination snapshot IDs are resolved afresh.
"""
import argparse
import fcntl
import json
from pathlib import Path
from core import SILVER, GOLD, PHYSICAL, table, bootstrap, spark_session, snapshot, encoded, publication, current
from run import validate
from dimensional import validate_relationships


def migrate(spark, inventory, activate=False):
    source = inventory['current']
    pins = json.loads(source['snapshots_json'])
    mapping = {}
    for name in SILVER+GOLD:
        physical = PHYSICAL.get(name, name)
        matches = [q for q in pins if q.split('.')[-1] == physical and
                   q in inventory['pins']]
        if len(matches) != 1:
            raise ValueError('Ambiguous/missing audited source: '+physical)
        mapping[name] = matches[0]
    if len(mapping) != len(pins) or len(set(mapping.values())) != len(pins):
        raise ValueError('Incomplete source publication inventory')
    if any(table(n) == q for n, q in mapping.items()):
        raise ValueError('Source and destination must be physically isolated')
    bootstrap(spark)
    if current(spark):
        raise ValueError('Canonical current already exists; use normal publication recovery')
    report = {'source_publication': source['publication_id'], 'tables': {}}
    from pyspark.sql import functions as F
    for name, original in mapping.items():
        destination = table(name)
        src = spark.read.option('snapshot-id', str(pins[original])).table(original)
        dst = spark.table(destination)
        if {f.name:(f.dataType,f.nullable) for f in src.schema} != {f.name:(f.dataType,f.nullable) for f in dst.schema}:
            raise ValueError('Schema mismatch: '+name)
        # Additive source evolution may append columns in a different order.
        # Compare named types/nullability and align every content comparison.
        src=src.select(*dst.columns)
        # A resumed prepare must match; a populated foreign table is not owned
        # merely because it happens to have the canonical name.
        if dst.limit(1).count():
            if src.exceptAll(dst).limit(1).count() or dst.exceptAll(src).limit(1).count():
                raise ValueError('Nonempty destination differs: '+name)
        else:
            src.writeTo(destination).overwrite(F.lit(True))
        dst = spark.table(destination)
        missing = src.exceptAll(dst).count()
        extra = dst.exceptAll(src).count()
        if missing or extra:
            raise ValueError('Content mismatch: '+name)
        report['tables'][destination] = dict(source=original,source_snapshot=pins[original],
            snapshot=snapshot(spark,destination),rows=dst.count(),missing=missing,extra=extra,
            schema_equal=True)
    validate_relationships(spark)
    counts = validate(spark)
    registry = next(q.rsplit('.',1)[0]+'.publication' for q in pins if q.endswith('.fact_aqi_daily'))
    old = spark.table(registry).where(F.col('publication_id') == source['publication_id']).collect()
    if len(old) != 1:
        raise ValueError('Original publication registry unavailable')
    record = old[0].asDict()
    inputs = json.loads(record['inputs_json'])
    inputs['__catalog_copy__'] = dict(source_publication=source['publication_id'],
        source_snapshots=pins,method='pinned_content_copy_fresh_snapshots')
    result = publication(spark,inputs,json.loads(record['policies_json']),
        dict(counts=counts,catalog_copy=report),operation='canonical_catalog_copy',activate=activate)
    report.update(publication_id=result['publication_id'],activated=activate,
                  source_catalog_untouched=True,original_snapshots_retained=True)
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inventory',required=True)
    parser.add_argument('--activate',action='store_true')
    args=parser.parse_args()
    with open('/tmp/tlcn-gold-writer.lock','w') as lease:
        fcntl.flock(lease,fcntl.LOCK_EX|fcntl.LOCK_NB)
        spark=spark_session()
        try:
            print('AQ_CATALOG_COPY '+encoded(migrate(spark,json.loads(Path(args.inventory).read_text()),args.activate)),flush=True)
        finally:spark.stop()

if __name__=='__main__':main()
