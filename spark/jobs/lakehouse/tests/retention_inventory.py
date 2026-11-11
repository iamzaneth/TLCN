"""Read-only clean publication reference validation."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from core import spark_session,encoded
from retention import inventory
spark=spark_session()
try:
    result=inventory(spark)
    if result['missing_references']:raise ValueError('Referenced Lakehouse snapshots missing')
    print('AQ_RETENTION '+encoded(result),flush=True)
finally:spark.stop()
