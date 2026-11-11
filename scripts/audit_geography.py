"""Read-only source dependency/geography consolidation audit."""
import hashlib
import json
from pathlib import Path
root=Path('data/landing/reference')
a=json.loads((root/'vietnam_administrative_divisions/all-province.json').read_text())
b=json.loads((root/'vietnamese-provinces-database/json/full_json_generated_data_vn_units.json').read_text())
old={str(r['id']):r for r in a};new={r['Code']:r for r in b}
wards=json.loads((root/'vietnam_administrative_divisions/all-ward.json').read_text())
old_wards={str(r['id']):r for r in wards};new_wards={r['Code']:r for p in b for r in p['Wards']}
report={'province_codes_old':sorted(old),'province_codes_new':sorted(new),'same_province_codes':set(old)==set(new),
 'province_name_differences':[{ 'code':k,'old':old[k]['name']['local'],'new':new[k]['Name']} for k in old.keys()&new.keys() if old[k]['name']['local']!=new[k]['Name']],
 'ward_codes_only_old':sorted(old_wards.keys()-new_wards.keys()),'ward_codes_only_new':sorted(new_wards.keys()-old_wards.keys()),
 'archipelago_components':[str(p) for p in (root/'vietnamese-provinces-database/json/geojson').glob('*/*/*.geojson') if 'hoang_sa' in p.name or 'truong_sa' in p.name],
 'consumer_scope':'Province boundaries + archipelago components; no ward-level analytical consumer implemented',
 'decision':'Use one reference for new Lakehouse province analytics; retain other raw source for audit. Ward identities are not asserted equivalent.',
 'source_deleted':False}
assert report['same_province_codes'] and len(new)==34 and len(report['archipelago_components'])==2
Path('reports/gold/aq_lakehouse/clean-geography-audit.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n')
print(json.dumps({k:v for k,v in report.items() if k not in ('province_codes_old','province_codes_new')},ensure_ascii=False))
