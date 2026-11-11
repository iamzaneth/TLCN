"""Independent calculations on actual pinned Gold, not synthetic result rows."""
import argparse
import json
import math
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from app.repositories.gold.client import TrinoClient
from app.repositories.history import HistoryRepository

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--trino',required=True);p.add_argument('--output',type=Path,required=True)
a=p.parse_args();c=TrinoClient(a.trino,timeout=120);h=HistoryRepository(c);pub=h.resolve()
f=h.pinned(pub,'fact_environmental_measurement')
rows=c.query("SELECT series_id,period_start_utc,metric,value,unit,lineage_json FROM "+f+" WHERE granularity='hourly' AND metric IN ('u10','v10','wind_vector_speed','wind_from_direction')")
groups={}
for row in rows:groups.setdefault((row['series_id'],row['period_start_utc']),{})[row['metric']]=row
checked=missing=0
for group in groups.values():
    assert set(group)=={'u10','v10','wind_vector_speed','wind_from_direction'}
    u,v=(group[m]['value'] for m in ('u10','v10'))
    if u is None or v is None:
        assert group['wind_vector_speed']['value'] is None and group['wind_from_direction']['value'] is None
        missing+=1;continue
    speed=math.hypot(u,v);direction=None if speed<=1e-12 else (270-math.degrees(math.atan2(v,u)))%360
    assert abs(group['wind_vector_speed']['value']-speed)<1e-10
    actual=group['wind_from_direction']['value']
    assert (actual is None)==(direction is None)
    if direction is not None:assert abs(actual-direction)<1e-10
    checked+=1
assert checked>0
r=h.pinned(pub,'fact_regulatory_exceedance')
verdicts=c.query('SELECT evaluation_kind,quality_status,count(*) n,count_if(exceedance IS NOT NULL) verdicts FROM '+r+' GROUP BY 1,2')
assert all(x['verdicts']==0 for x in verdicts),'Model instantaneous source cannot certify interval exceedance'
a.output.write_text(json.dumps(dict(publication_id=pub['publication_id'],wind_pairs_checked=checked,
    missing_pairs=missing,regulatory_evidence=verdicts,limitations='Bounded real-source fixture; not all historical values'),indent=2)+'\n')
print('Scientific checks passed:',checked,'wind pairs')
