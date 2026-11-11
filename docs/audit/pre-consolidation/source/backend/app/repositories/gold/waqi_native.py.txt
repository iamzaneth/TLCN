"""Read station-level WAQI CSV history from the native Gold release."""
import json
import re

from app.repositories.base import DataSourceUnavailable
from app.repositories.gold.serving import GoldServingRepository, literal


class WaqiNativeHistoryRepository:
    def __init__(self, client, schema='gold'):
        self.serving = GoldServingRepository(client, schema, 'native_sources')

    def _tables(self, release_id=None):
        release = self.serving.resolve(release_id)
        rows = self.serving.client.query(
            'SELECT input_snapshots_json FROM ' + self.serving.prefix + 'gold_release WHERE release_id='
            + literal(release['release_id']) + ' AND channel=' + literal('native_sources')
        )
        if len(rows) != 1:
            raise DataSourceUnavailable('WAQI native release metadata is unavailable')
        try:
            snapshots = json.loads(rows[0]['input_snapshots_json'])
            station_snapshot = snapshots['nessie.silver.waqi_station']
            source_snapshot = snapshots['nessie.silver.waqi_station_source']
            if any(type(value) is not int or value <= 0 for value in (station_snapshot, source_snapshot)):
                raise ValueError('Invalid station snapshots')
        except (KeyError, TypeError, ValueError) as exc:
            raise DataSourceUnavailable('WAQI station dimensions are absent from this Gold release') from exc
        return (
            release,
            self.serving.table('fact_waqi_station_daily_native', release),
            'nessie.silver.waqi_station FOR VERSION AS OF ' + str(station_snapshot),
            'nessie.silver.waqi_station_source FOR VERSION AS OF ' + str(source_snapshot),
        )

    def stations(self):
        release, fact, stations, sources = self._tables()
        rows = self.serving.client.query(
            'SELECT s.station_id,s.station_name,s.location_label,src.source_station_key,min(f.observation_date) first_date,'
            'max(f.observation_date) last_date,count(DISTINCT f.observation_date) observed_days '
            'FROM ' + fact + ' f JOIN ' + stations + ' s ON s.station_id=f.station_id '
            'JOIN ' + sources + ' src ON src.station_id=f.station_id AND src.dataset_id=f.dataset_id '
            'WHERE f.release_id=' + literal(release['release_id']) +
            ' AND src.source_station_key IS NOT NULL GROUP BY s.station_id,s.station_name,s.location_label,src.source_station_key ORDER BY s.station_name LIMIT 5000'
        )
        for row in rows:
            row['source_station_key'] = str(row['source_station_key']).replace('\\', '/').rsplit('/', 1)[-1]
        return {'release_id': release['release_id'], 'stations': rows}

    def history(self, station_id, pollutant='aqi', start=None, end=None, limit=25000, release_id=None):
        if not re.fullmatch(r'[a-f0-9]{64}', station_id):
            raise ValueError('Invalid station identifier')
        if pollutant not in {'aqi', 'pm25', 'pm10', 'o3', 'no2', 'so2', 'co'}:
            raise ValueError('Unknown WAQI pollutant')
        if start and end and start > end:
            raise ValueError('Start date must not follow end date')
        release, fact, _, _ = self._tables(release_id)
        filters = [
            'release_id=' + literal(release['release_id']),
            'station_id=' + literal(station_id),
            'pollutant=' + literal(pollutant),
        ]
        if start:
            filters.append('observation_date>=DATE ' + literal(start))
        if end:
            filters.append('observation_date<=DATE ' + literal(end))
        limit = min(max(int(limit), 1), 25000)
        rows = self.serving.client.query(
            'SELECT observation_date,pollutant,provider_aqi,aqi_origin,aqi_scheme,quality_status,missing_reason '
            'FROM ' + fact + ' WHERE ' + ' AND '.join(filters) +
            ' ORDER BY observation_date LIMIT ' + str(limit + 1)
        )
        if len(rows) > limit:
            raise ValueError('History result exceeds limit; narrow the date range')
        return {'release_id': release['release_id'], 'station_id': station_id, 'pollutant': pollutant, 'rows': rows}
