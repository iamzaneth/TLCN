"""Provider-specific interpretation. Historical Silver/Gold units are untouched."""
import math
from datetime import datetime, timezone
from urllib.parse import urlsplit

POLLUTANTS = ('pm25', 'pm10', 'o3', 'no2', 'so2', 'co')
NINJAS_NAMES = {'pm25': 'PM2.5', 'pm10': 'PM10', 'o3': 'O3', 'no2': 'NO2', 'so2': 'SO2', 'co': 'CO'}
UNIT_CONTRACT = 'https://api-ninjas.com/api/airquality'


def number(value, minimum=0, maximum=10000):
    if isinstance(value, bool):
        return None
    try:
        result = float(value)
        return result if math.isfinite(result) and minimum <= result <= maximum else None
    except (ValueError, TypeError):
        return None


def instant(value):
    if value is None:
        return None
    try:
        result = value if isinstance(value, datetime) else datetime.fromisoformat(str(value).replace('Z', '+00:00'))
        return result.astimezone(timezone.utc) if result.tzinfo else None
    except (ValueError, TypeError):
        return None


def safe_url(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = urlsplit(value)
        return value if parsed.scheme == 'https' and parsed.hostname and not parsed.username and not parsed.password else None
    except ValueError:
        return None


def waqi_readings(payload, requested_uid, errors=None):
    data = payload.get('data')
    if payload.get('status') != 'ok' or not isinstance(data, dict) or str(data.get('idx')) != str(requested_uid):
        raise ValueError('Provider UID/status mismatch')
    errors = errors if isinstance(errors, dict) else {}
    city = data.get('city') if isinstance(data.get('city'), dict) else {}
    geo = city.get('geo')
    lat, lon = geo if isinstance(geo, list) and len(geo) == 2 else (None, None)
    iaqi = data.get('iaqi') if isinstance(data.get('iaqi'), dict) else {}
    def value(key, minimum=0, maximum=10000):
        item = iaqi.get(key)
        canonical = {'t': 'temperature', 'h': 'humidity', 'p': 'pressure', 'w': 'wind_speed', 'wd': 'wind_direction'}.get(key, key)
        return None if key in errors or canonical in errors else number(item.get('v'), minimum, maximum) if isinstance(item, dict) else None
    readings = [dict(pollutant=p, aqi=value(p)) for p in POLLUTANTS]
    weather = {key: value(key, minimum, maximum) for key, minimum, maximum in
               [('t', -100, 80), ('h', 0, 100), ('p', 0, 10000), ('w', 0, 10000), ('wd', 0, 360)]}
    return dict(latitude=lat, longitude=lon, display_name=str(city.get('name') or requested_uid),
                overall_aqi=number(data.get('aqi')), dominant_pollutant=data.get('dominentpol') if data.get('dominentpol') in POLLUTANTS else None,
                observed_at_utc=instant((data.get('time') or {}).get('iso')), measurements=readings, weather=weather,
                source_url=safe_url(city.get('url')),
                attribution=[dict(name=str(a.get('name', 'WAQI')), url=safe_url(a.get('url'))) for a in data.get('attributions', []) if isinstance(a, dict)])


def ninjas_readings(snapshot):
    errors = snapshot.get('validation_errors') or {}
    measurements = []
    for p in POLLUTANTS:
        native = NINJAS_NAMES[p]
        rejected = p in errors or native in errors
        aqi = None if rejected else number(snapshot.get(p + '_aqi'))
        concentration = None if rejected else number(snapshot.get(p + '_concentration'), maximum=1e9)
        measurements.append(dict(pollutant=p, aqi=aqi, concentration_native=concentration,
                                 native_unit='µg/m³', concentration_standard=concentration, standard_unit='µg/m³'))
    return measurements


def freshness(source, observed, collected, validation, now, threshold):
    basis = 'observation' if source == 'waqi' and observed else 'collection' if collected else 'unavailable'
    clock = observed if basis == 'observation' else collected
    age = int((now - clock).total_seconds()) if clock else None
    status = ('invalid' if validation == 'invalid' or (age is not None and age < -300) else
              'unavailable' if validation == 'unavailable' or age is None else 'stale' if age > threshold else
              'partially_valid' if validation == 'partial' or (source == 'waqi' and not observed) else 'fresh')
    return dict(status=status, basis=basis, age_seconds=max(0, age) if age is not None else None, threshold_seconds=threshold)
