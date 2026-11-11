"""Real schema-bootstrap replay must preserve all thirty table snapshot heads."""
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from core import SILVER,GOLD,bootstrap,table,snapshot,spark_session,current,encoded
spark=spark_session()
try:
    names=SILVER+GOLD+('publication','current')
    before={table(n):snapshot(spark,table(n)) for n in names}
    head=current(spark)
    bootstrap(spark)
    after={table(n):snapshot(spark,table(n)) for n in names}
    assert before==after
    assert current(spark)==head
    print('AQ_BOOTSTRAP_IDEMPOTENT '+encoded(dict(tables=len(names),publication_id=head['publication_id'],all_snapshots_unchanged=True)),flush=True)
finally:spark.stop()
