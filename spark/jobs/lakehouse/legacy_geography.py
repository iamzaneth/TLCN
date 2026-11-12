"""Adapt legacy administrative boundaries into current Gold geography inputs."""
from collections import defaultdict
from pathlib import PurePosixPath
from core import encoded, identity


def adapt(units, boundaries, metadata, metadata_file_id, hierarchy_file_id, verified_files, successful_runs):
    """Validate and group individual legacy geometries by source component."""
    from shapely import wkb
    from shapely.ops import unary_union
    if not metadata_file_id or not hierarchy_file_id or not isinstance(metadata, dict):
        raise ValueError('Verified administrative metadata is required')
    current = [u for u in units if u['is_current']]
    by_version = {}
    provinces = {}
    for unit in current:
        if unit['created_by_run_id'] not in successful_runs:
            raise ValueError('Administrative unit came from an incomplete run')
        version = unit['admin_unit_version_id']
        if version in by_version:
            raise ValueError('Duplicate administrative unit version')
        by_version[version] = unit
        if unit['admin_level'] == 1:
            code = unit['admin_code']
            if code in provinces:
                raise ValueError('Duplicate province code')
            provinces[code] = unit
    if len(provinces) != 34:
        raise ValueError('Expected 34 verified province identities')
    version = identity(metadata)
    grouped = defaultdict(list)
    for boundary in boundaries:
        if boundary['ingestion_run_id'] not in successful_runs:
            raise ValueError('Boundary came from an incomplete run')
        unit = by_version.get(boundary['admin_unit_version_id'])
        if unit is None:
            raise ValueError('Boundary has no current administrative unit')
        path = PurePosixPath(boundary['source_file'])
        special = 'hoang_sa' in path.name or 'truong_sa' in path.name
        if unit['admin_level'] == 1:
            province = unit['admin_code']; kind = 'mainland'
        elif special and unit['admin_level'] == 2:
            province = unit['parent_code']; kind = 'archipelago'
        else:
            continue
        if province not in provinces:
            raise ValueError('Boundary province is unresolved')
        file_id = verified_files.get((boundary['source_file'], boundary['source_file_sha256']))
        if not file_id or boundary['srid'] != 4326:
            raise ValueError('Boundary source or CRS is unverified')
        geom = wkb.loads(bytes(boundary['boundary_wkb']))
        if geom.is_empty or not geom.is_valid:
            raise ValueError('Invalid boundary geometry')
        grouped[province, path.stem, kind, file_id].append(geom)
    result = []
    for (province, component, kind, file_id), geometries in grouped.items():
        geom = unary_union(geometries)
        if geom.is_empty or not geom.is_valid:
            raise ValueError('Invalid merged boundary geometry')
        result.append(dict(geography_id=version, province_id=province, component_id=component,
            name=provinces[province]['name_vi'], component_kind=kind, boundary_wkb=bytes(geom.wkb),
            boundary_sha256=identity(geom.wkb.hex()), source_file_id=file_id))
    mainland = [r['province_id'] for r in result if r['component_kind'] == 'mainland']
    if len(mainland) != 34 or set(mainland) != set(provinces):
        raise ValueError('Province mainland boundary inventory is incomplete or duplicated')
    if sum(r['component_kind'] == 'archipelago' for r in result) != 2:
        raise ValueError('Both archipelago boundaries are required')
    locations = [dict(location_id=code, location_grain='province', name=u['name_vi'], province_id=code,
        latitude=None, longitude=None, mapping_status='verified', spatial_representation='province_area',
        metadata_json=encoded(dict(metadata, metadata_file_id=metadata_file_id, hierarchy_file_id=hierarchy_file_id)))
        for code, u in sorted(provinces.items())]
    return result, locations


def prepare_pinned(spark, manifest, dataset_id, metadata, bronze_records):
    """Read pinned admin tables and translate the current province snapshot."""
    from legacy_snapshots import GEOGRAPHY_TABLES, read
    from pyspark.sql import functions as F
    def records(name):
        return [r.asDict(recursive=True) for r in read(spark, manifest,
            'nessie.silver.' + name, GEOGRAPHY_TABLES).toLocalIterator()]
    successful = {r['run_id'] for r in records('ingestion_run') if r['status'] == 'succeeded'}
    unit_rows = records('admin_unit')
    boundaries = [r for r in records('admin_boundary') if r['dataset_id'] == dataset_id]
    provenance = [r for r in records('admin_unit_source') if r['dataset_id'] == dataset_id]
    current_ids = {r['admin_unit_version_id'] for r in provenance if r['ingestion_run_id'] in successful}
    units = [r for r in unit_rows if r['admin_unit_version_id'] in current_ids and r['is_current']]
    active = {r['admin_unit_version_id'] for r in units}
    boundaries = [r for r in boundaries if r['admin_unit_version_id'] in active]
    verified = {}; by_path = {}
    prefix = PurePosixPath('reference/vietnamese-provinces-database')
    for item in bronze_records:
        rec = item['record']
        try:
            rel = PurePosixPath(item['relative_path']).relative_to(prefix).as_posix()
        except ValueError:
            raise ValueError('Foreign administrative Bronze path') from None
        if rec['dataset_id'] != str(prefix) or rel in by_path or not rec['file_id']:
            raise ValueError('Invalid administrative Bronze inventory')
        by_path[rel] = rec['file_id']
        verified[rel, rec['sha256']] = rec['file_id']
    return adapt(units, boundaries, metadata, by_path.get('json/vn_provinces_metadata.json'),
        by_path.get('json/full_json_generated_data_vn_units.json'), verified, successful)


def materialize_pinned(spark, manifest, dataset_id, metadata, bronze_records):
    """Stage verified current administrative data under the writer lease."""
    from core import KEYS, frame, rows, table, upsert
    from dependencies import geographic_change
    from incremental import reconcile
    boundaries, locations = prepare_pinned(spark, manifest, dataset_id, metadata, bronze_records)
    change = geographic_change(rows(spark, 'geography'), boundaries)
    if change['kind'] not in ('initial', 'unchanged'):
        # Rebuilding geographic dependencies requires the existing full-scope
        # policy in sources.geography; never silently publish a partial update.
        raise ValueError('Geography changed: complete dependent rebuild required')
    reconcile(spark, table('geography'), frame(spark, 'geography', boundaries), KEYS['geography'])
    upsert(spark, 'location', locations)
    return {'provinces': len(locations), 'components': len(boundaries),
            'geography_id': identity(metadata), 'dependency_change': change}
