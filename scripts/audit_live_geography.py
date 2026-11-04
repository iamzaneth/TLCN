"""Read-only coverage evidence from a running validated Live API; no DB writes."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import urllib.request

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--api', default='http://127.0.0.1:8002')
parser.add_argument('--output', type=Path, default=Path('reports/live/geography.json'))
args = parser.parse_args()
with urllib.request.urlopen(args.api + '/api/live/locations?limit=1000', timeout=60) as response:
    data = json.load(response)
rows = data['locations']
report = {'checked_at_utc': datetime.now(timezone.utc).isoformat(), 'operational_rows': len(rows), 'providers': {}}
combined, eligible_combined, fresh_combined = set(), set(), set()
for source in ('waqi', 'api_ninjas'):
    configured = [r for r in rows if r['source'] == source]
    mapped = [r for r in configured if r['mapped']]
    eligible = [r for r in mapped if r['overall_aqi'] is not None and r['verification_status'] == 'verified' and r['validation_status'] in ('valid', 'partial')]
    fresh = [r for r in eligible if r['freshness']['status'] == 'fresh']
    provinces = {r['province_code'] for r in mapped}
    eligible_provinces = {r['province_code'] for r in eligible}
    fresh_provinces = {r['province_code'] for r in fresh}
    combined |= provinces
    eligible_combined |= eligible_provinces
    fresh_combined |= fresh_provinces
    report['providers'][source] = dict(configured=len(configured), mapped_locations=len(mapped), mapped_provinces=len(provinces), eligible_locations=len(eligible), eligible_provinces=len(eligible_provinces), fresh_provinces=len(fresh_provinces))
report.update(combined_provinces=len(combined), eligible_provinces=len(eligible_combined), fresh_provinces=len(fresh_combined))
ids = {'api_ninjas:tp-ho-chi-minh', 'api_ninjas:khanh-hoa', 'waqi:8641', 'waqi:12488'}
fields = ['id','latitude','longitude','declared_province_code','declared_province_name','province_code','mapped','spatial_validation_status','spatial_candidates','verification_status','collected_at_utc','observed_at_utc']
report['reviewed'] = [{k: r.get(k) for k in fields} for r in rows if r['id'] in ids]
report['limits'] = 'No production collector changes, coordinate rewriting, new observations or induced cloud events.'
args.output.parent.mkdir(parents=True, exist_ok=True)
args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
print(json.dumps(report, ensure_ascii=False, indent=2))
