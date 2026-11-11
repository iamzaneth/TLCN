"""Content-selective Iceberg replacement, including absent keys and empty scopes.

The desired frame must represent the *complete* declared scope. Changes are
computed against a stable head under the whole-build writer lease. Unchanged
rows are never submitted to MERGE; failed candidates remain behind pinned reads.
"""
import time
from functools import reduce
from operator import and_


def reconcile(spark, qualified, desired, keys, scope=None):
    from pyspark.sql import functions as F
    started = time.monotonic()
    columns = spark.table(qualified).columns
    desired = desired.select(*columns).persist()
    delta = None
    try:
        if desired.where(reduce(lambda a, b: a | b, (F.col(k).isNull() for k in keys))).limit(1).count():
            raise ValueError('NULL replacement key: ' + qualified)
        if desired.groupBy(*keys).count().where('count > 1').limit(1).count():
            raise ValueError('Duplicate replacement key: ' + qualified)
        if scope is not None and desired.where(~F.coalesce(scope, F.lit(False))).limit(1).count():
            raise ValueError('Replacement row outside declared scope: ' + qualified)
        before = spark.table(qualified)
        if scope is not None:
            before = before.where(scope)
        # EXCEPT ALL compares every value, including NULL, units and lineage.
        # Keys are unique, so changed rows can safely be matched for updates.
        changed = desired.exceptAll(before.select(*columns)).withColumn('_delete', F.lit(False))
        deleted = before.join(desired.select(*keys), keys, 'left_anti').select(*columns).withColumn('_delete', F.lit(True))
        delta = changed.unionByName(deleted).persist()
        counts = {r['_delete']: r['count'] for r in delta.groupBy('_delete').count().collect()}
        if counts:
            delta.createOrReplaceTempView('_lakehouse_delta')
            match = ' AND '.join('t.`'+k+'` = s.`'+k+'`' for k in keys)
            assignment = ','.join('t.`'+c+'`=s.`'+c+'`' for c in columns)
            names = ','.join('`'+c+'`' for c in columns)
            values = ','.join('s.`'+c+'`' for c in columns)
            spark.sql('MERGE INTO '+qualified+' t USING _lakehouse_delta s ON '+match+
                      ' WHEN MATCHED AND s._delete THEN DELETE'+
                      ' WHEN MATCHED THEN UPDATE SET '+assignment+
                      ' WHEN NOT MATCHED AND NOT s._delete THEN INSERT ('+names+') VALUES ('+values+')')
        return {'upserts': counts.get(False, 0), 'deletes': counts.get(True, 0),
                'seconds': time.monotonic()-started, 'unchanged': not counts}
    finally:
        if delta is not None:
            delta.unpersist()
        desired.unpersist()
