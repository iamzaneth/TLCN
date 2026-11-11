"""Initialize canonical empty schemas without processing or activating data."""
from core import bootstrap, spark_session

if __name__ == '__main__':
    spark = spark_session()
    try:
        bootstrap(spark)
        print('AQ_SCHEMAS_READY publication_not_required=true', flush=True)
    finally:
        spark.stop()
