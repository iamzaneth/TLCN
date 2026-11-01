"""Separate window inputs from release outputs without changing observations."""
from datetime import timezone


def utc_hour(row):
    value = row['hour_start_utc']
    # Spark TIMESTAMP is returned naive in this job's pinned UTC session.
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def split_inputs(rows, start, end):
    """Keep halo for AQI and next endpoint for derivation, never as published facts."""
    if start >= end:
        raise ValueError('Nonempty release scope required')
    published = [r for r in rows if start <= utc_hour(r) < end]
    reference = [r for r in rows if utc_hour(r) < end]
    return published, reference


def uses_air_quality_timeline(schema, channel):
    return channel in ('air_quality', 'provider_air_quality') or (
        schema.startswith('gold_test_') and channel == 'model_aqi_1day')
