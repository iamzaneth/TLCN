"""Read-only reconciliation of admin emission API against its pinned Gold facts."""
import argparse
import json
from pathlib import Path
import sys
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))
from app.repositories.gold.client import TrinoClient
from app.repositories.gold.serving import GoldServingRepository, literal


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-url', default='http://127.0.0.1:8027')
    parser.add_argument('--output', type=Path, default=ROOT / 'reports/emissions/live-verification.json')
    args = parser.parse_args()
    def read(path):
        with urlopen(args.base_url + '/api/admin/emissions/' + path, timeout=40) as response:
            return json.load(response)

    catalog = read('catalog')
    serving = GoldServingRepository(TrinoClient('http://127.0.0.1:8083', timeout=60), channel='native_sources')
    release = serving.resolve(catalog['release_id'])
    table = serving.table('fact_emission_aggregate_native', release)
    results = dict(catalog=catalog, checks=[])
    for pollutant in sorted({r['pollutant'] for r in catalog['periods']}):
        for period_type in ('month', 'year'):
            year = max(r['year'] for r in catalog['periods'] if r['pollutant'] == pollutant and r['period_type'] == period_type)
            path = f'overview?pollutant={pollutant}&period_type={period_type}&year={year}&release_id={release["release_id"]}'
            data = read(path)
            sql = ('SELECT quantity_native FROM ' + table + ' WHERE ' + serving.release_filter(release) +
                   " AND country_code='VNM' AND aggregation_level='totals' AND pollutant=" + literal(pollutant) +
                   ' AND period_type=' + literal(period_type) + ' AND year(period_start)=' + str(year))
            raw = serving.client.query(sql)
            expected = sum(r['quantity_native'] for r in raw)
            assert abs(data['total'] - expected) <= max(1, abs(expected)) * 1e-12
            assert data['release_id'] == release['release_id'] and data['periods'] == len(raw)
            if data['sectors']:
                drill = read(path + '&sector=' + data['sectors'][0]['sector'])
                assert drill['total'] == data['total'] and drill['subsectors']
            results['checks'].append(dict(pollutant=pollutant, period_type=period_type, year=year,
                total=data['total'], periods=data['periods'], unit=data['unit'], sectors=len(data['sectors']),
                sql=sql, query_id=serving.client.last_query_id))
        for source_type in ('point-source', 'gadm-aggregation'):
            year = max(r['year'] for r in catalog['source_options'] if r['pollutant'] == pollutant and r['source_type'] == source_type)
            path = f'sources?pollutant={pollutant}&year={year}&source_type={source_type}&release_id={release["release_id"]}'
            first, second = read(path), read(path + '&page=1')
            assert first['records'] > 25 and len(first['rows']) == 25
            assert not ({r['source_id'] for r in first['rows']} & {r['source_id'] for r in second['rows']})
            assert first['maximum'] == first['rows'][0]['quantity']
            if source_type == 'gadm-aggregation':
                assert all(r['latitude'] is None and r['longitude'] is None for r in first['rows'])
            assert read(path + '&search=not-a-real-source')['records'] == 0
            results['checks'].append(dict(pollutant=pollutant, source_type=source_type, year=year,
                records=first['records'], partial_records=first['partial_records'], pagination='passed'))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(results, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(dict(status='passed', checks=len(results['checks']), output=str(args.output)), ensure_ascii=False))


if __name__ == '__main__':
    main()
