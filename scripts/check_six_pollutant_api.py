"""ASGI to real Trino acceptance for v2 only; retired method requests must fail; read-only."""
import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from fastapi.testclient import TestClient
from app.main import create_app
from app.core.config import Settings

params=dict(start='2003-01-02T17:00:00Z',end='2003-01-03T17:00:00Z',resolution='daily',admin_code='48')
result={}
for schema,method,expected in [('gold_test_model_aqi_six_1day','cams-model-aqi-trapezoidal-v2',41)]:
    app=create_app(Settings(gold_schema=schema,gold_channel='model_aqi_1day',gold_trino_uri='http://127.0.0.1:8083'))
    with TestClient(app) as api:
        response=api.get('/api/gold/model-aqi',params=dict(params,method_version=method))
        assert response.status_code==200,response.text
        data=response.json();assert len(data['rows'])==1 and data['rows'][0]['aqi']==expected
        assert data['method_version']==method and len(data['included_pollutants'])==6
        assert data['rows'][0]['aqi_origin']=='model_estimated'
        cal=api.get('/api/gold/provinces/48/aqi-calendar',params=dict(months=12,end='2003-01-03',source='cams',method_version=method))
        assert cal.status_code==200,cal.text
        calendar=cal.json();assert calendar['valid_days']==1
        day=next(r for r in calendar['rows'] if r['date']=='2003-01-03')
        assert day['aqi']==expected and day['method_version']==method
        result[schema]=dict(method=method,province='48',daily_aqi=expected,calendar_valid_days=calendar['valid_days'],included_pollutants=data['included_pollutants'])
        if method.endswith('v2'):
            default=api.get('/api/gold/model-aqi',params=params)
            assert default.status_code==200 and default.json()['method_version']==method
            unsupported=api.get('/api/gold/model-aqi',params=dict(params,method_version='unrecognized'))
            assert unsupported.status_code==422
            retired=api.get('/api/gold/model-aqi',params=dict(params,method_version='cams-model-aqi-trapezoidal-v1'))
            assert retired.status_code==422
            retired_calendar=api.get('/api/gold/provinces/48/aqi-calendar',params=dict(method_version='cams-model-aqi-trapezoidal-v1'))
            assert retired_calendar.status_code==422
Path('reports/gold/aqi_historical_optimization/v2_only/api-verification.json').write_text(json.dumps(result,indent=2)+'\n')
print('REAL_V2_ONLY_API_VERIFIED',json.dumps(result),flush=True)
