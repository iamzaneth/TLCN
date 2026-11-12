import json
from datetime import datetime, timezone
import pytest
from core import identity
from grib import FIELD_SPECS
from legacy_cams import adapt_cube
from physics import CONTRACTS


def inputs():
    when = datetime(2025, 1, 1, tzinfo=timezone.utc)
    base = dict(dataset_id='ds', valid_time=when, grid_id='old-grid', bronze_batch_id='batch', ingestion_run_id='run')
    cube = {**base, **{name: [1., 2.] for name in CONTRACTS}}
    grid = dict(grid_id='old-grid', row_count=1, column_count=2)
    points = [dict(grid_id='old-grid', grid_point_id=i, latitude=10., longitude=105. + i) for i in range(2)]
    metadata = {name: {**base, 'column_name': name, 'metadata_json': json.dumps(dict(paramId=FIELD_SPECS[name][0], shortName=FIELD_SPECS[name][1], units=spec[0], uvRelativeToGrid=0))} for name, spec in CONTRACTS.items()}
    files = {name: 'file-' + name for name in CONTRACTS}
    return cube, grid, points, metadata, files


def test_wide_cube_translates_all_metrics_and_preserves_wind_metadata():
    cube, grid, points, metadata, files = inputs()
    grid_id, rows = adapt_cube(cube, grid, list(reversed(points)), metadata, files)
    assert grid_id == identity('ordered-cams-grid', ([10., 10.], [105., 106.]))
    assert len(rows) == len(CONTRACTS)
    wind = next(row for row in rows if row['metric'] == 'u10')
    assert wind['values'] == [1., 2.] and json.loads(wind['conversion_json'])['metadata']['uvRelativeToGrid'] == 0


def test_cube_rejects_mismatched_attempt_and_grid():
    cube, grid, points, metadata, files = inputs()
    metadata['u10']['ingestion_run_id'] = 'other'
    with pytest.raises(ValueError, match='provenance'):
        adapt_cube(cube, grid, points, metadata, files)
    metadata['u10']['ingestion_run_id'] = 'run'
    points[1]['grid_point_id'] = 3
    with pytest.raises(ValueError, match='contiguous'):
        adapt_cube(cube, grid, points, metadata, files)


def test_adapted_wide_cube_drives_current_gold_calculation(monkeypatch):
    import copy
    import sys
    import types
    from datetime import date, timedelta
    from unittest.mock import MagicMock
    from aqi.engine import HOUR, local_day_bounds
    import cams
    day=date(2003,1,3); start,_=local_day_bounds(day)
    measured={'pm2p5':25.,'pm10':50.,'co':30000.,'no2':200.,'so2':350.,'o3':200.,'u10':3.,'v10':4.}
    data=[]
    for i in range(-11,25):
        cube,grid,points,metadata,files=inputs()
        cube['valid_time']=start+i*HOUR
        grid['row_count']=grid['column_count']=1; points=points[:1]
        for metric in CONTRACTS:
            cube[metric]=[measured.get(metric,1.)]
            metadata[metric]['valid_time']=cube['valid_time']
        _,rows=adapt_cube(cube,grid,points,metadata,files)
        data.extend(rows)
    functions=MagicMock()
    functions.col.return_value.__ge__.return_value=True
    functions.col.return_value.__le__.return_value=True
    monkeypatch.setitem(sys.modules,'pyspark',types.ModuleType('pyspark'))
    sql=types.ModuleType('pyspark.sql'); sql.functions=functions
    monkeypatch.setitem(sys.modules,'pyspark.sql',sql)
    spark=MagicMock()
    spark.table.return_value.where.return_value.limit.return_value.collect.return_value=[
        types.SimpleNamespace(asDict=lambda recursive=True,r=r:copy.deepcopy(r)) for r in data]
    monkeypatch.setattr(cams,'rows',lambda s,n:[{'grid_id':data[0]['grid_id']}] if n=='cams_grid' else [])
    monkeypatch.setattr(cams,'spatial_cache',lambda s,g:{'01':[{'point_index':0,'weight':1.}]})
    output={}; monkeypatch.setattr(cams,'upsert',lambda s,n,rows:output.setdefault(n,copy.deepcopy(rows)))
    result=cams.compute(spark,day,day+timedelta(days=1),{'cams':{'minimum_spatial_coverage':.95}})
    assert result['model_hourly']==24 and result['eligible_model_days']==1
    assert output['aqi_daily'][0]['value']==188.
    assert all(row['value']==100. for row in output['aqi_hourly'])
