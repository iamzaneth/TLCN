"""Spark catalog session and exact current Iceberg snapshot resolution."""
import os
from pyspark.sql import SparkSession

def spark_session(master=None):
    from writer_fence import acquire_from_environment
    acquire_from_environment()
    key, secret = os.environ["MINIO_ROOT_USER"], os.environ["MINIO_ROOT_PASSWORD"]
    builder=SparkSession.builder.appName("aq-lakehouse")
    if master is not None:builder=builder.master(master)
    spark=(builder
           .config("spark.sql.catalog.nessie.s3.access-key-id", key)
           .config("spark.sql.catalog.nessie.s3.secret-access-key", secret)
           .config("spark.hadoop.fs.s3a.access.key",key)
           .config("spark.hadoop.fs.s3a.secret.key",secret)
           .config("spark.sql.session.timeZone","UTC")
           .config("spark.sql.shuffle.partitions","2")
           .config("spark.sql.adaptive.enabled","true").getOrCreate())
    spark.sparkContext.setLogLevel("WARN")
    return spark


def snapshot(spark,table):
    spark.catalog.refreshTable(table)
    # Iceberg currentSnapshot is the catalog head, including after a table
    # rollback. MAX(committed_at) can select a newer abandoned snapshot.
    iceberg=spark._jvm.org.apache.iceberg.spark.Spark3Util.loadIcebergTable(spark._jsparkSession,table)
    iceberg.refresh()
    current=iceberg.currentSnapshot()
    return int(current.snapshotId()) if current is not None else None
