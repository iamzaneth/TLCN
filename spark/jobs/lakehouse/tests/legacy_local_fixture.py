"""In-memory Bronze metadata for tests using a local temporary filesystem."""
from datetime import datetime, timezone
from pyspark.sql import types as T
from core import identity


def batch(spark, common, base, dataset, batch_id, files, metadata):
    schema=T.StructType([T.StructField('source_file',T.StringType(),False),
        T.StructField('file_format',T.StringType(),False),T.StructField('file_size',T.LongType(),False),
        T.StructField('file_sha256',T.StringType(),False),T.StructField('bronze_object',T.StringType(),False)])
    now=datetime.now(timezone.utc); source,name=dataset.lower().split('/')
    return common.BronzeBatch(base,source,name,batch_id,now.date(),now,
        identity(sorted((r['relative_file'],r['sha256'],r['bytes']) for r in files)),
        len(files),None,spark.createDataFrame(metadata,schema))
