"""Snapshot manifest for a legacy Silver input to a coordinated Gold build.

This manifest is deliberately separate from the current publication pointer.
Callers must archive it in the build contract and validate it at activation;
constructing a manifest alone does not make a build eligible for publication.
"""
from core import identity

# Every relation consulted to build historical WAQI records is pinned together.
WAQI_TABLES = frozenset({
    'nessie.silver.ingestion_run',
    'nessie.silver.waqi_station_source',
    'nessie.silver.waqi_station_variable',
    'nessie.silver.waqi_daily_observation',
})
EMISSION_TABLES = frozenset({
    'nessie.silver.ingestion_run',
    'nessie.silver.variable',
    'nessie.silver.emission_aggregate',
    'nessie.silver.emission_source',
    'nessie.silver.emission_source_observation',
})
CAMS_TABLES = frozenset({
    'nessie.silver.ingestion_run',
    'nessie.silver.cams_grid',
    'nessie.silver.cams_grid_point',
    'nessie.silver.cams_cube_standard',
    'nessie.silver.cams_cube_standard_source',
    'nessie.silver.cams_message_metadata',
})
GEOGRAPHY_TABLES = frozenset({
    'nessie.silver.ingestion_run',
    'nessie.silver.admin_unit',
    'nessie.silver.admin_unit_source',
    'nessie.silver.admin_boundary',
})
PROVIDER_TABLES = frozenset({
    'nessie.silver.ingestion_run',
    'nessie.silver.provider_scope',
    'nessie.silver.provider_revision',
})


def validate_manifest(manifest, expected_tables=WAQI_TABLES):
    """Fail closed on incomplete or foreign relations and invalid snapshot IDs."""
    if not isinstance(manifest, dict) or set(manifest) != {'version', 'snapshots', 'fingerprint'}:
        raise ValueError('Invalid legacy Silver manifest')
    if manifest['version'] != 1 or type(manifest['version']) is not int:
        raise ValueError('Unsupported legacy Silver manifest version')
    pins = manifest['snapshots']
    if not isinstance(pins, dict) or set(pins) != set(expected_tables):
        raise ValueError('Incomplete or foreign legacy Silver snapshot inventory')
    if any(type(pin) is not int or pin <= 0 for pin in pins.values()):
        raise ValueError('Invalid legacy Silver snapshot ID')
    if manifest['fingerprint'] != identity('legacy-silver-snapshots-v1', pins):
        raise ValueError('Legacy Silver snapshot manifest fingerprint mismatch')
    return manifest


def capture(spark, tables=WAQI_TABLES):
    """Capture nonempty Iceberg snapshots without changing any table head."""
    from core import snapshot
    if frozenset(tables) not in (WAQI_TABLES, EMISSION_TABLES, CAMS_TABLES, GEOGRAPHY_TABLES, PROVIDER_TABLES):
        raise ValueError('Unrecognized legacy Silver relation')
    pins = {name: snapshot(spark, name) for name in sorted(tables)}
    manifest = {'version': 1, 'snapshots': pins,
                'fingerprint': identity('legacy-silver-snapshots-v1', pins)}
    return validate_manifest(manifest, tables)


def read(spark, manifest, qualified, expected_tables=WAQI_TABLES):
    """Read only the explicitly pinned version of a validated relation."""
    validate_manifest(manifest, expected_tables)
    if qualified not in manifest['snapshots']:
        raise ValueError('Legacy Silver relation is not pinned')
    return spark.read.option('snapshot-id', str(manifest['snapshots'][qualified])).table(qualified)


def bind_build(contract, manifest, kind='waqi'):
    """Freeze one legacy Silver snapshot manifest within a coordinated build."""
    inventories = {'waqi': WAQI_TABLES, 'emissions': EMISSION_TABLES, 'cams': CAMS_TABLES, 'geography': GEOGRAPHY_TABLES}
    if kind not in inventories:
        raise ValueError('Unknown legacy Silver source')
    validate_manifest(manifest, inventories[kind])
    if not isinstance(contract, dict) or not contract.get('build_id'):
        raise ValueError('Coordinated build identity required')
    key = 'legacy_' + kind + '_snapshots'
    previous = contract.get(key)
    if previous is not None and previous != manifest:
        raise ValueError('Legacy WAQI snapshots changed during build')
    # Copy so the caller cannot silently change the stored manifest in place.
    contract[key] = {
        'version': manifest['version'], 'snapshots': dict(manifest['snapshots']),
        'fingerprint': manifest['fingerprint'],
    }
    return contract


def verify_build_snapshots(spark, contract):
    """Prove all legacy snapshots bound to a build are still readable."""
    inventories = {'waqi': WAQI_TABLES, 'emissions': EMISSION_TABLES,
                   'cams': CAMS_TABLES, 'geography': GEOGRAPHY_TABLES}
    for kind, tables in inventories.items():
        manifest = contract.get('legacy_' + kind + '_snapshots')
        if manifest is None:
            continue
        validate_manifest(manifest, tables)
        for name in sorted(tables):
            read(spark, manifest, name, tables).limit(1).collect()
    for entry in contract.get('legacy_provider_snapshots',{}).values():
        manifest=entry['manifest']
        validate_manifest(manifest,PROVIDER_TABLES)
        for name in sorted(PROVIDER_TABLES):read(spark,manifest,name,PROVIDER_TABLES).limit(1).collect()
