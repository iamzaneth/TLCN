"""Bounded original-GRIB wind verification in existing isolated test tables."""
import sys,json,math
from pathlib import Path
from datetime import date
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import core
from pyspark.sql import functions as F
namespace=sys.argv[1]
if not namespace.startswith('aq_equivalence_') or not namespace[len('aq_equivalence_'):].isalnum():raise ValueError('Isolated test namespace required')
core.table=lambda n:'nessie.'+namespace+'.'+('s_' if n in core.SILVER else 'g_')+core.PHYSICAL.get(n,n)
from cams import ingest,compute
from analytics import metric_aggregates
from atmosphere import wind
spark=core.spark_session()
try:
    start,end=date(2003,1,2),date(2003,1,3)
    policy=json.loads((core.HERE/'policies.json').read_text())
    spark._lakehouse_input_files=[]
    ingestion=ingest(spark,Path('/opt/spark/work-dir/landing'),'isolated-wind-verification',start,end)
    result=compute(spark,start,end,policy)
    ids=[r.series_id for r in spark.table(core.table('series')).where("source_system='cams'").select('series_id').collect()]
    result.update(metric_aggregates(spark,ids,[2003]))
    rows=spark.table(core.table('metric_period')).where("granularity='hourly' AND metric IN ('u10','v10','wind_vector_speed','wind_from_direction') AND period_start_utc>=TIMESTAMP '2003-01-01 17:00:00' AND period_start_utc<TIMESTAMP '2003-01-02 17:00:00'").collect()
    groups={}
    for row in rows:groups.setdefault((row.series_id,row.period_start_utc),{})[row.metric]=row.asDict()
    checked=0;available=0
    for group in groups.values():
        if not {'u10','v10','wind_vector_speed','wind_from_direction'}.issubset(group):raise ValueError('Missing derived vector product')
        u,v=group['u10'],group['v10'];speed,direction=wind(u['value'],v['value'],earth_relative=True)
        for metric,expected in [('wind_vector_speed',speed),('wind_from_direction',direction)]:
            actual=group[metric]['value']
            assert (actual is None)==(expected is None)
            if actual is not None:assert abs(actual-expected)<1e-10
        available+=int(speed is not None);checked+=1
    assert available>0
    print('AQ_WIND_VALIDATED '+core.encoded(dict(namespace=namespace,ingestion=ingestion,result=result,vector_samples=checked,available_samples=available,publication_modified=False)),flush=True)
finally:spark.stop()
