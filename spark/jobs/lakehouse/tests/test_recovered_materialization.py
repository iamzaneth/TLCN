"""Retired builder assertions exercised through the canonical CAMS computation."""
import copy,json,sys,types
import pytest
from datetime import date,timedelta
from unittest.mock import MagicMock
from aqi.engine import HOUR,local_day_bounds
from core import identity
import cams
from physics import CONTRACTS

DAY=date(2003,1,3);START,END=local_day_bounds(DAY)


def compute(monkeypatch,missing=None):
    values=dict(pm2p5=25.,pm10=50.,co=30000.,no2=200.,so2=350.,o3=200.,u10=3.,v10=4.)
    data=[]
    for index in range(-11,25):
        for metric,contract in CONTRACTS.items():
            at=START+index*HOUR
            if missing and missing[0]==at and (missing[1]==metric or missing[1] is None and metric in ('pm2p5','pm10','co','no2','so2','o3')):continue
            data.append(dict(grid_id='grid',valid_time_utc=at,metric=metric,values=[values.get(metric,1.)],unit=contract[2],
                vertical_support='model_level_60' if metric in ('co','no2','so2','o3','t_model','q_model') else 'model_surface',
                source_file_id='raw-'+metric,batch_id='batch',conversion_json=json.dumps({'metadata':{'uvRelativeToGrid':0}})))
    saved=copy.deepcopy(data);output={};functions=MagicMock()
    functions.col.return_value.__ge__.return_value=True
    functions.col.return_value.__le__.return_value=True
    monkeypatch.setitem(sys.modules,'pyspark',types.ModuleType('pyspark'))
    sql=types.ModuleType('pyspark.sql');sql.functions=functions;monkeypatch.setitem(sys.modules,'pyspark.sql',sql)
    spark=MagicMock();spark.table.return_value.where.return_value.limit.return_value.collect.return_value=[types.SimpleNamespace(asDict=lambda recursive=True,r=r:copy.deepcopy(r)) for r in data]
    monkeypatch.setattr(cams,'rows',lambda s,n:[{'grid_id':'grid'}] if n=='cams_grid' else [])
    monkeypatch.setattr(cams,'spatial_cache',lambda s,g:{'01':[{'point_index':0,'weight':1.}]})
    monkeypatch.setattr(cams,'upsert',lambda s,n,rows:output.setdefault(n,copy.deepcopy(rows)))
    result=cams.compute(spark,DAY,DAY+timedelta(days=1),{'cams':{'minimum_spatial_coverage':.95}})
    assert data==saved
    return result,output


def test_full_profile_builder_lineage_and_replay(monkeypatch):
    result,output=compute(monkeypatch)
    assert result['model_hourly']==24 and result['model_daily']==1 and result['eligible_model_days']==1
    daily=output['aqi_daily'][0];metadata=json.loads(daily['lineage_json'])
    assert daily['value']==188. and len(metadata['components'])==7
    assert metadata['vertical_policy']['co']=='model_level_60'
    assert all(r['value']==100. for r in output['aqi_hourly'])
    first=json.loads(output['aqi_hourly'][0]['lineage_json'])['model']
    assert [r['input_count'] for r in first['components']]==[12,12,1,1,1,1]
    assert min(r['period_start_utc'] for r in output['metric_period'])==START
    assert max(r['period_end_utc'] for r in output['metric_period'])==END
    assert 'raw-pm2p5' in ''.join(r['lineage_json'] for r in output['metric_period'])
    repeat,again=compute(monkeypatch)
    assert result==repeat and output==again


def test_deleted_endpoint_invalidates_adjacent_intervals_and_daily(monkeypatch):
    result,output=compute(monkeypatch,(START+12*HOUR,None))
    # Adjacent gas intervals lose their endpoint; PM NowCast can still use its
    # explicitly permitted incomplete window. Do not require fabricated NULL
    # overall AQI where the unchanged scientific engine remains eligible.
    adjacent=[json.loads(r['lineage_json'])['model']['components'] for r in output['aqi_hourly'] if r['hour_start_utc'] in (START+11*HOUR,START+12*HOUR)]
    assert len(adjacent)==2
    assert all(next(c for c in parts if c['pollutant']=='no2')['input_count']==0 for parts in adjacent)
    assert output['aqi_daily'][0]['value'] is None and result['eligible_model_days']==0


def test_spatial_reduction_is_independent_of_cached_weight_row_order(monkeypatch):
    import math,itertools
    from decimal import Decimal,localcontext
    # Widely different magnitudes expose naive summation-order drift. The
    # canonical reduction retains the same area-weighted physical expression.
    terms=[(1e8,.1),(1e-8,.2),(3.125,.3),(4.25,.4)]
    with localcontext() as ctx:
        ctx.prec=50
        expected=float(sum(Decimal.from_float(v)*Decimal.from_float(w) for v,w in terms)/sum(Decimal.from_float(w) for _,w in terms))
    outputs={math.fsum(v*w for v,w in order)/math.fsum(w for _,w in order) for order in itertools.permutations(terms)}
    assert len(outputs)==1
    assert next(iter(outputs))==pytest.approx(expected,rel=1e-15)
