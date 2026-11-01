"""Regression: dashboard batches pollutants while preserving history pagination and scope."""
from datetime import datetime,timedelta,timezone
import base64
import json
from threading import Lock
from app.repositories.gold.history import GoldHistoryRepository
from app.repositories.gold.serving import GoldServingRepository
from app.repositories.gold.dashboard_history import read_dashboard_history


def context(n):
    start=datetime(2025,1,1,17,tzinfo=timezone.utc)
    return {'timeline_id':'pinned','segments':[dict(start=(start+timedelta(days=i)).isoformat(),
        end=(start+timedelta(days=i+1)).isoformat(),release_id=f'r{i}',compatibility_id='lane',
        method_version='vn1',snapshots={'mart_air_quality_hourly':123,'mart_air_quality_daily':456},
        series=[dict(series_id='s',source_system='cams',applicability_profile='area_estimate')]) for i in range(n)]}


class Client:
    def __init__(self):self.sql=[];self.lock=Lock()
    def query(self,sql):
        with self.lock:self.sql.append(sql)
        return []


def test_all_six_pollutants_share_one_scan_and_narrow_projection():
    client=Client();h=GoldHistoryRepository(GoldServingRepository(client));c=context(20)
    r=read_dashboard_history(h,c,'daily',c['segments'][0]['start'],c['segments'][-1]['end'],{})
    assert len(client.sql)==2  # 16 + 4 segments; previously 2 pages x 6 pollutants
    assert all("pollutant='" not in sql for sql in client.sql)
    assert all(sql.startswith('SELECT series_id,location_id,admin_code,source,pollutant,unit,') for sql in client.sql)
    assert max(sql.count('FOR VERSION AS OF') for sql in client.sql)==16
    assert r['published_timeline_id']=='pinned'
    assert r['published_release_ids']==sorted(f'r{i}' for i in range(20))


def test_monthly_preserves_weighted_daily_statistics_and_complete_month_pages():
    client=Client();h=GoldHistoryRepository(GoldServingRepository(client));c=context(40)
    read_dashboard_history(h,c,'monthly',c['segments'][0]['start'],c['segments'][-1]['end'],{})
    assert len(client.sql)==2  # calendar months, not partial monthly averages
    assert all('sum(concentration_sum)/nullif(sum(valid_hours),0)' in sql for sql in client.sql)
    assert all('avg(aqi)' not in sql.lower() for sql in client.sql)


def test_row_cursors_do_not_duplicate_segment_pages():
    class History:
        def __init__(self):self.calls=[]
        def select(self,c,*args,**kwargs):return c['segments'],None,None,[]
        def air_quality(self,*args,**kwargs):
            page=kwargs['_page'];cursor=kwargs['cursor'];self.calls.append((page,bool(cursor)))
            next_page=page if not cursor else page+16 if page==0 else None
            token=base64.urlsafe_b64encode(json.dumps({'page':next_page}).encode()).decode() if next_page is not None else None
            return {'rows':[{'id':f'{page}-{bool(cursor)}'}],'next_cursor':token,'published_timeline_id':'pinned'}
    h=History();c=context(17)
    r=read_dashboard_history(h,c,'daily',c['segments'][0]['start'],c['segments'][-1]['end'],{})
    assert sorted(h.calls)==[(0,False),(0,True),(16,False),(16,True)]
    assert len({row['id'] for row in r['rows']})==4
